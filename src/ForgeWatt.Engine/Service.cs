using System.Text.Json;

namespace ForgeWatt.Engine;

public sealed class Service
{
    private readonly Dictionary<string, (Controller Controller, Simulator Simulator)> windows = [];

    public Service(string plantJson, IEnumerable<string> modelJson)
    {
        using var source = JsonDocument.Parse(plantJson);
        Plant = new Plant(source.RootElement);
        foreach (var text in modelJson)
        {
            using var model = JsonDocument.Parse(text);
            var controller = new Controller(Plant, model.RootElement);
            windows[model.RootElement.GetProperty("window").GetString()!] = (controller, new Simulator(Plant, controller));
        }
    }

    public Plant Plant { get; }

    public Outcome Run(string window, string strategy) => Find(window).Simulator.Run(strategy);

    public double[] Forecast(string window, int t)
    {
        var controller = Find(window).Controller;
        if (t < controller.Start || t > controller.Stop - Controller.Horizon)
        {
            throw new ArgumentException($"Time must be between {controller.Start} and {controller.Stop - Controller.Horizon}");
        }
        return controller.Forecast(t);
    }

    public string Simulate(string window, string strategy)
    {
        var outcome = Run(window, strategy);
        return Json.Write(writer =>
        {
            writer.WriteString("window", window);
            writer.WriteString("strategy", strategy);
            writer.WriteNumber("bill", Math.Round(outcome.Bill));
            writer.WriteNumber("moved", Math.Round(outcome.Moved));
            writer.WriteStartArray("months");
            foreach (var month in outcome.Months)
            {
                writer.WriteStartObject();
                writer.WriteNumber("month", month.Month);
                writer.WriteNumber("energy", Math.Round(month.Energy));
                writer.WriteNumber("demand", Math.Round(month.Demand));
                writer.WriteNumber("wear", Math.Round(month.Wear));
                writer.WriteNumber("peak", Math.Round(month.Peak, 1));
                writer.WriteEndObject();
            }
            writer.WriteEndArray();
            writer.Series("grid", outcome.Grid, 2);
            writer.Series("stored", outcome.Stored, 1);
        });
    }

    private (Controller Controller, Simulator Simulator) Find(string window) =>
        windows.TryGetValue(window, out var found) ? found : throw new ArgumentException($"Unknown window: {window}");
}
