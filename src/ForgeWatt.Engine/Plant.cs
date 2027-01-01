using System.Text.Json;

namespace ForgeWatt.Engine;

public sealed class Plant
{
    public const int SlotsPerDay = 96;
    private static readonly DateOnly FirstDay = new(2018, 1, 1);

    public Plant(JsonElement source)
    {
        Load = Json.Doubles(source.GetProperty("load"));
        Tier = [.. source.GetProperty("tier").GetString()!.Select(mark => mark - '0')];
        if (Load.Length != Tier.Length || Load.Length % SlotsPerDay != 0)
        {
            throw new InvalidDataException("The plant data is incomplete");
        }
        var config = source.GetProperty("config");
        Battery = new Battery(config);
        var energy = config.GetProperty("tariff").GetProperty("energy");
        var rates = new Dictionary<string, double[]>
        {
            ["summer"] = Json.Doubles(energy.GetProperty("summer")),
            ["winter"] = Json.Doubles(energy.GetProperty("winter")),
            ["springAutumn"] = Json.Doubles(energy.GetProperty("springAutumn")),
        };
        Month = new int[Load.Length];
        Weekday = new int[Load.Length];
        Price = new double[Load.Length];
        MonthLeft = new double[Load.Length];
        for (var t = 0; t < Load.Length; t++)
        {
            var date = DateOf(t);
            Month[t] = date.Month;
            Weekday[t] = ((int)date.DayOfWeek + 6) % 7;
            Price[t] = rates[SeasonOf(date.Month)][Tier[t]];
            var days = DateTime.DaysInMonth(date.Year, date.Month) - date.Day + 1;
            MonthLeft[t] = (days * SlotsPerDay - t % SlotsPerDay) / (31.0 * SlotsPerDay);
        }
    }

    public double[] Load { get; }
    public int[] Tier { get; }
    public int[] Month { get; }
    public int[] Weekday { get; }
    public double[] Price { get; }
    public double[] MonthLeft { get; }
    public Battery Battery { get; }
    public int Size => Load.Length;

    public static DateOnly DateOf(int t) => FirstDay.AddDays(t / SlotsPerDay);

    private static string SeasonOf(int month) => month switch
    {
        6 or 7 or 8 => "summer",
        11 or 12 or 1 or 2 => "winter",
        _ => "springAutumn",
    };
}
