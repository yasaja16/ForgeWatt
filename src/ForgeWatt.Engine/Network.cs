using System.Text.Json;

namespace ForgeWatt.Engine;

public enum Activation { Relu, Tanh }

public sealed class Network
{
    private readonly double[][] weights;
    private readonly double[][] biases;
    private readonly Activation hidden;
    private readonly bool boundOutput;

    public Network(JsonElement layers, Activation hidden, bool boundOutput)
    {
        this.hidden = hidden;
        this.boundOutput = boundOutput;
        weights = [.. layers.EnumerateArray().Select(layer => layer.GetProperty("weights").EnumerateArray().SelectMany(Json.Doubles).ToArray())];
        biases = [.. layers.EnumerateArray().Select(layer => Json.Doubles(layer.GetProperty("biases")))];
    }

    public int Inputs => weights[0].Length / biases[0].Length;

    public double[] Run(ReadOnlySpan<double> input)
    {
        if (input.Length != Inputs)
        {
            throw new ArgumentException($"Expected {Inputs} inputs but received {input.Length}");
        }
        var values = input.ToArray();
        for (var depth = 0; depth < weights.Length; depth++)
        {
            var last = depth == weights.Length - 1;
            var next = new double[biases[depth].Length];
            for (var row = 0; row < next.Length; row++)
            {
                var total = biases[depth][row];
                var offset = row * values.Length;
                for (var column = 0; column < values.Length; column++)
                {
                    total += weights[depth][offset + column] * values[column];
                }
                next[row] = last
                    ? boundOutput ? Math.Tanh(total) : total
                    : hidden == Activation.Relu ? Math.Max(total, 0) : Math.Tanh(total);
            }
            values = next;
        }
        return values;
    }
}
