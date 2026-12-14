using KeelMatrix.MatExport;

if (args.Length != 2 || args[1] is not ("small" or "full"))
{
    throw new ArgumentException("Provide an output directory and either 'small' or 'full'.");
}

if (Environment.GetEnvironmentVariable("KEELMATRIX_NO_TELEMETRY") != "1")
{
    throw new InvalidOperationException("Set KEELMATRIX_NO_TELEMETRY=1 before running the corpus.");
}

Directory.CreateDirectory(args[0]);
WriteSmall(Path.Combine(args[0], "types.mat"));
if (args[1] == "full")
{
    WriteLarge(Path.Combine(args[0], "64mib.mat"), blocks: 64);
    WriteLarge(Path.Combine(args[0], "over2gib.mat"), blocks: 2049);
}

static void WriteSmall(string path)
{
    double[] doubles =
    [
        1, -2, 3, BitConverter.UInt64BitsToDouble(0x8000000000000000), 0,
        double.PositiveInfinity, double.NegativeInfinity, BitConverter.UInt64BitsToDouble(0x7FF8000000001234),
        double.Epsilon, 9.5, 10.25, -11.5, -12.25, double.MaxValue, 14.5,
    ];
    float[] singles =
    [
        101, -102, 103, BitConverter.UInt32BitsToSingle(0x80000000), 0,
        float.PositiveInfinity, float.NegativeInfinity, BitConverter.UInt32BitsToSingle(0x7FC01234),
        float.Epsilon, 109.5f, 110.25f, -111.5f, -112.25f, float.MaxValue, 114.5f,
    ];
    using var writer = MatFileWriter.CreateNew(path,
        [new("measurements", 3, 5, MatNumericType.Double), new("Measurements", 3, 5, MatNumericType.Single)]);
    int offset = 0;
    foreach (int columns in new[] { 2, 1, 2 })
    {
        int elements = 3 * columns;
        writer.AppendColumns("measurements", doubles.AsSpan(offset, elements), columns);
        writer.AppendColumns("Measurements", singles.AsSpan(offset, elements), columns);
        // Reuse both buffers immediately. Earlier writes must retain the original bits.
        doubles.AsSpan(offset, elements).Clear();
        singles.AsSpan(offset, elements).Clear();
        offset += elements;
    }

    writer.Complete();
}

static void WriteLarge(string path, int blocks)
{
    const int rows = 16;
    const int columnsPerBlock = 8192;
    const long retainedLimit = 16 * 1024 * 1024;
    var data = new double[rows * columnsPerBlock];
    using var writer = MatFileWriter.CreateNew(path, [new("large", rows, columnsPerBlock * blocks, MatNumericType.Double)]);
    long baseline = 0;
    long peakIncrease = 0;
    for (int block = 0; block < blocks; block++)
    {
        long offset = (long)block * data.Length;
        for (int i = 0; i < data.Length; i++)
        {
            data[i] = offset + i + 0.25;
        }

        writer.AppendColumns("large", data, columnsPerBlock);
        if (block == 7)
        {
            baseline = GC.GetTotalMemory(forceFullCollection: true);
        }
        else if (block % 32 == 31 || block == blocks - 1)
        {
            peakIncrease = Math.Max(peakIncrease, GC.GetTotalMemory(forceFullCollection: true) - baseline);
        }
    }

    if (peakIncrease > retainedLimit)
    {
        throw new InvalidOperationException($"Retained managed memory increased by {peakIncrease:N0} bytes.");
    }

    writer.Complete();
    Console.WriteLine($"{Path.GetFileName(path)}: {blocks} × 1 MiB, {new FileInfo(path).Length:N0} file bytes, "
        + $"peak increase after collection {peakIncrease:N0} bytes (block 8 baseline {baseline:N0} bytes).");
}
