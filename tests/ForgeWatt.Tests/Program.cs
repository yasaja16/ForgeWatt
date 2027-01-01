using System.Text.Json;
using ForgeWatt.Engine;

var root = AppContext.BaseDirectory;
while (!File.Exists(Path.Combine(root, "config.json")))
{
    root = Path.GetDirectoryName(root) ?? throw new DirectoryNotFoundException("Run the tests from inside the project folder");
}

string Read(params string[] path) => File.ReadAllText(Path.Combine([root, .. path]));
var windows = new[] { "autumn", "winter" };
var service = new Service(Read("site", "data", "plant.json"), windows.Select(name => Read("site", "data", $"model-{name}.json")));
var battery = service.Plant.Battery;
var failed = 0;

void Check(string name, bool passed)
{
    Console.WriteLine($"{(passed ? "pass" : "FAIL")}  {name}");
    failed += passed ? 0 : 1;
}

bool Close(double a, double b, double share) => Math.Abs(a - b) <= share * Math.Max(1, Math.Abs(b));

bool Refuses(Action action)
{
    try
    {
        action();
        return false;
    }
    catch (ArgumentException)
    {
        return true;
    }
}

Check("the year has 365 days", service.Plant.Size == 365 * Plant.SlotsPerDay);
Check("1 January 2018 is a Monday", service.Plant.Weekday[0] == 0);

foreach (var window in windows)
{
    using var expected = JsonDocument.Parse(Read("tests", $"expected-{window}.json"));
    var bills = expected.RootElement.GetProperty("bills");
    foreach (var strategy in Simulator.Strategies)
    {
        Check($"{window}, {strategy}: bill matches the Python training run", Close(service.Run(window, strategy).Bill, bills.GetProperty(strategy).GetDouble(), 0.002));
    }
    var agent = service.Run(window, "agent");
    var grid = Json.Doubles(expected.RootElement.GetProperty("grid"));
    Check($"{window}: first three days follow the same path", grid.Select((value, i) => Math.Abs(value - agent.Grid[i])).Max() < 0.5);
    Check($"{window}: battery stays within its limits", agent.Stored.All(value => value >= -1e-6 && value <= battery.Capacity + 1e-6));
    Check($"{window}: nothing is sold back to the grid", agent.Grid.All(value => value >= -1e-9));
    Check($"{window}: no plan beats perfect foresight", Simulator.Strategies.All(strategy => service.Run(window, strategy).Bill >= bills.GetProperty("best").GetDouble()));
    using var model = JsonDocument.Parse(Read("site", "data", $"model-{window}.json"));
    var forecast = service.Forecast(window, model.RootElement.GetProperty("start").GetInt32() + 40);
    var wanted = Json.Doubles(expected.RootElement.GetProperty("forecast"));
    Check($"{window}: forecast matches the Python network", forecast.Zip(wanted).All(pair => Math.Abs(pair.First - pair.Second) < 0.05));
    Check($"{window}: times outside the window are refused", Refuses(() => service.Forecast(window, 0)));
}

var full = battery.Apply(battery.Capacity, new Request(1, double.MaxValue), 10);
Check("a full battery does not charge", full.Grid == 10 && full.Energy == battery.Capacity);
var empty = battery.Apply(0, new Request(-1, double.MaxValue), 10);
Check("an empty battery does not discharge", empty.Grid == 10 && empty.Energy == 0);
var shaved = battery.Apply(battery.Capacity / 2, new Request(0, 200), 60);
Check("the ceiling holds the grid draw down", Close(shaved.Grid * 4, 200, 1e-9));
Check("unknown names are refused", Refuses(() => service.Run("spring", "agent")) && Refuses(() => service.Run("winter", "guess")));

Console.WriteLine(failed == 0 ? "All checks passed" : $"{failed} checks failed");
return failed == 0 ? 0 : 1;
