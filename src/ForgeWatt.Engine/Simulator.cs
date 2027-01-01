namespace ForgeWatt.Engine;

public sealed record MonthBill(int Month, double Energy, double Demand, double Wear, double Peak)
{
    public double Total => Energy + Demand + Wear;
}

public sealed record Outcome(string Strategy, IReadOnlyList<MonthBill> Months, double[] Grid, double[] Stored, double Moved)
{
    public double Bill => Months.Sum(month => month.Total);
}

public sealed class Simulator(Plant plant, Controller controller)
{
    public static readonly string[] Strategies = ["none", "rule", "agent"];

    public Outcome Run(string strategy)
    {
        if (!Strategies.Contains(strategy))
        {
            throw new ArgumentException($"Unknown strategy: {strategy}");
        }
        return Play(strategy, (t, energy, peak) => strategy switch
        {
            "rule" => controller.Rule(t, peak),
            "agent" => controller.Agent(t, energy, peak),
            _ => new Request(0, double.MaxValue),
        });
    }

    private Outcome Play(string strategy, Func<int, double, double, Request> decide)
    {
        var length = controller.Stop - controller.Start;
        var grid = new double[length];
        var stored = new double[length];
        var months = new List<MonthBill>();
        var energy = plant.Battery.Capacity / 2;
        var moved = 0.0;
        for (var i = 0; i < length; i++)
        {
            var t = controller.Start + i;
            var peak = months.Count > 0 && months[^1].Month == plant.Month[t] ? months[^1].Peak : 0;
            var flow = plant.Battery.Apply(energy, decide(t, energy, peak), plant.Load[t]);
            energy = flow.Energy;
            moved += flow.Moved;
            grid[i] = flow.Grid;
            stored[i] = energy;
            Record(months, t, flow.Grid, flow.Moved);
        }
        return new Outcome(strategy, months, grid, stored, moved);
    }

    private void Record(List<MonthBill> months, int t, double grid, double moved)
    {
        if (months.Count == 0 || months[^1].Month != plant.Month[t])
        {
            months.Add(new MonthBill(plant.Month[t], 0, 0, 0, 0));
        }
        var month = months[^1];
        var peak = Math.Max(month.Peak, grid * 4);
        months[^1] = month with
        {
            Energy = month.Energy + grid * plant.Price[t],
            Wear = month.Wear + moved * plant.Battery.Wear,
            Peak = peak,
            Demand = peak * plant.Battery.DemandCharge,
        };
    }
}
