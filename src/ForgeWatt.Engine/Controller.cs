using System.Text.Json;

namespace ForgeWatt.Engine;

public sealed class Controller
{
    public const int Horizon = 16;
    private const int LookBack = 32;
    private readonly Plant plant;
    private readonly Network forecaster;
    private readonly Network policy;
    private readonly double floor;

    public Controller(Plant plant, JsonElement model)
    {
        this.plant = plant;
        Start = model.GetProperty("start").GetInt32();
        Stop = model.GetProperty("stop").GetInt32();
        floor = model.GetProperty("floor").GetDouble();
        forecaster = new Network(model.GetProperty("forecaster"), Activation.Relu, false);
        policy = new Network(model.GetProperty("policy"), Activation.Tanh, true);
    }

    public int Start { get; }
    public int Stop { get; }

    public double[] Forecast(int t)
    {
        var last = plant.Size - 1;
        var input = new List<double>(forecaster.Inputs);
        for (var i = 1; i <= LookBack; i++)
        {
            input.Add(plant.Load[t - i] / 100);
        }
        for (var i = 0; i < Horizon; i++)
        {
            input.Add(plant.Load[t + i - Plant.SlotsPerDay] / 100);
        }
        for (var i = 0; i < Horizon; i++)
        {
            input.Add(plant.Load[t + i - 7 * Plant.SlotsPerDay] / 100);
        }
        for (var i = 0; i < Horizon; i++)
        {
            input.Add(plant.Tier[Math.Min(t + i, last)] / 2.0);
        }
        var angle = Angle(t);
        input.Add(Math.Sin(angle));
        input.Add(Math.Cos(angle));
        input.AddRange(OneHot(plant.Weekday[t]));
        input.AddRange(OneHot(plant.Weekday[Math.Min(t + Horizon - 1, last)]));
        return [.. forecaster.Run([.. input]).Select(value => Math.Max(value * 100, 0))];
    }

    public Request Rule(int t, double peak) =>
        new(plant.Tier[t] switch { 0 => 1, 2 => -1, _ => 0 }, Math.Max(peak, floor));

    public Request Agent(int t, double energy, double peak)
    {
        var last = plant.Size - 1;
        var forecast = Forecast(t);
        var input = new List<double>(policy.Inputs);
        input.AddRange(forecast.Select(value => value / 100));
        for (var ahead = 0; ahead < 64; ahead += 4)
        {
            input.Add(plant.Price[Math.Min(t + ahead, last)] / 200);
        }
        var angle = Angle(t);
        input.Add(Math.Sin(angle));
        input.Add(Math.Cos(angle));
        input.Add(plant.Weekday[t] == 5 ? 1 : 0);
        input.Add(plant.Weekday[t] == 6 ? 1 : 0);
        input.Add(plant.Load[t - 1] / 100);
        input.Add(plant.MonthLeft[t]);
        input.Add(energy / plant.Battery.Capacity);
        input.Add(peak / 600);
        input.Add(Math.Clamp(peak - forecast.Max() * 4, -600, 600) / 600);
        var output = policy.Run([.. input]);
        return new Request(output[0], Math.Max((output[1] + 1) * 350, peak));
    }

    private static double Angle(int t) => 2 * Math.PI * (t % Plant.SlotsPerDay) / Plant.SlotsPerDay;

    private static double[] OneHot(int day)
    {
        var marks = new double[7];
        marks[day] = 1;
        return marks;
    }
}
