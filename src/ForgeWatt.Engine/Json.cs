using System.Text;
using System.Text.Json;

namespace ForgeWatt.Engine;

public static class Json
{
    public static double[] Doubles(JsonElement list) => [.. list.EnumerateArray().Select(item => item.GetDouble())];

    public static string Write(Action<Utf8JsonWriter> fill)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream))
        {
            writer.WriteStartObject();
            fill(writer);
            writer.WriteEndObject();
        }
        return Encoding.UTF8.GetString(stream.ToArray());
    }

    public static void Series(this Utf8JsonWriter writer, string name, IEnumerable<double> values, int digits)
    {
        writer.WriteStartArray(name);
        foreach (var value in values)
        {
            writer.WriteNumberValue(Math.Round(value, digits));
        }
        writer.WriteEndArray();
    }
}
