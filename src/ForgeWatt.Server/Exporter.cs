using System.Text.Json;
using ForgeWatt.Engine;

namespace ForgeWatt.Server;

public static class Exporter
{
    public static string Build(Service service, string window)
    {
        var length = service.Run(window, "none").Grid.Length;
        var start = Enumerable.Range(0, service.Plant.Size).First(t => service.Plant.Month[t] == (window == "autumn" ? 9 : 11));
        return Json.Write(writer =>
        {
            writer.WriteNumber("start", start);
            writer.WriteStartObject("plans");
            foreach (var strategy in Simulator.Strategies)
            {
                writer.WritePropertyName(strategy);
                writer.WriteRawValue(service.Simulate(window, strategy));
            }
            writer.WriteEndObject();
            writer.WriteStartArray("forecasts");
            for (var t = start; t <= start + length - Controller.Horizon; t++)
            {
                writer.WriteStartArray();
                foreach (var value in service.Forecast(window, t))
                {
                    writer.WriteNumberValue(Math.Round(value));
                }
                writer.WriteEndArray();
            }
            writer.WriteEndArray();
        });
    }
}
