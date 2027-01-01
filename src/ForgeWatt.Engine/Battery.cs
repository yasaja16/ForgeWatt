using System.Text.Json;

namespace ForgeWatt.Engine;

public readonly record struct Request(double Power, double Ceiling);

public readonly record struct Flow(double Energy, double Grid, double Moved);

public sealed class Battery
{
    public Battery(JsonElement config)
    {
        var battery = config.GetProperty("battery");
        Capacity = battery.GetProperty("capacityKwh").GetDouble();
        Step = battery.GetProperty("powerKw").GetDouble() / 4;
        Efficiency = battery.GetProperty("efficiency").GetDouble();
        Wear = battery.GetProperty("wearPerKwh").GetDouble();
        DemandCharge = config.GetProperty("tariff").GetProperty("demandPerKw").GetDouble();
    }

    public double Capacity { get; }
    public double Step { get; }
    public double Efficiency { get; }
    public double Wear { get; }
    public double DemandCharge { get; }

    public Flow Apply(double energy, Request request, double load)
    {
        var wanted = Math.Clamp(request.Power, -1, 1) * Step;
        wanted = Math.Max(Math.Min(wanted, request.Ceiling / 4 - load), -Step);
        var charge = Math.Min(Math.Max(wanted, 0), (Capacity - energy) / Efficiency);
        var discharge = Math.Min(Math.Min(Math.Max(-wanted, 0), energy * Efficiency), load);
        return new Flow(energy + charge * Efficiency - discharge / Efficiency, load + charge - discharge, charge + discharge);
    }
}
