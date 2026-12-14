using System;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using KeelMatrix.MatExport;
using KeelMatrix.Telemetry;

Require(Environment.GetEnvironmentVariable("KEELMATRIX_NO_TELEMETRY") == "1", "Set the process opt-out before running this test.");
int? unavailableError = args.Length == 0 ? null : int.Parse(args[0]);
// Inspect lazy initialization in a fresh installed consumer without emitting an event.
var usage = typeof(MatFileWriter).Assembly.GetType("KeelMatrix.MatExport.MatUsage", throwOnError: true)!;
var client = (Lazy<Client>)usage.GetField("Client", BindingFlags.Static | BindingFlags.NonPublic)!.GetValue(null)!;
var directory = Directory.CreateTempSubdirectory("matexport-publication-");
const string name = "SyntheticMatrix";
MatMatrixDefinition[] definitions = [new(name, 1, 1, MatNumericType.Double)];

try
{
    string path = Path.Combine(directory.FullName, "synthetic.mat");
    using (var writer = MatFileWriter.CreateNew(path, definitions))
    {
        Expect(MatExportErrorCode.IncompleteFile, () => writer.Complete());
        writer.AppendColumns(name, new double[] { 7 }, 1);
        try
        {
            writer.Complete(new CancellationToken(canceled: true));
            throw new InvalidOperationException("Canceled publication succeeded.");
        }
        catch (OperationCanceledException)
        {
        }
    }
    Require(!client.IsValueCreated && !File.Exists(path), "An abandoned export became eligible or visible.");

    using (var writer = Open(path))
    {
        File.WriteAllText(path, "synthetic destination marker");
        CheckFailure(writer, unavailableError);
    }
    Require(File.ReadAllText(path) == "synthetic destination marker", "Publication replaced a competing file.");
    File.Delete(path);
    Require(!client.IsValueCreated, "A failed publication became eligible.");

    if (unavailableError.HasValue)
    {
        using (var writer = Open(path))
        {
            CheckFailure(writer, unavailableError);
        }
        Require(!File.Exists(path) && !client.IsValueCreated, "An unsupported rename published or became eligible.");
    }
    else
    {
        using var ready = new Barrier(2);
        Task PublishInParallel(string file) => Task.Run(() =>
        {
            using var writer = Open(file);
            Require(ready.SignalAndWait(TimeSpan.FromSeconds(15)), "Independent writers did not reach publication together.");
            writer.Complete();
        });

        string other = Path.Combine(directory.FullName, "synthetic-other.mat");
        await Task.WhenAll(PublishInParallel(path), PublishInParallel(other));
        Require(File.Exists(path) && File.Exists(other), "Independent publications did not produce both outputs.");
        File.Delete(path);
        using (var writer = Open(path))
        {
            writer.Complete();
        }
        Require(File.Exists(path), "A repeated publication failed.");
        Require(client.IsValueCreated, "Successful publication did not initialize telemetry.");
        var implementation = typeof(Client).GetField("client", BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(client.Value);
        Require(implementation?.GetType().Name == "NullTelemetryClient", "The shared client did not honor process opt-out.");
    }

    Require(!directory.EnumerateFiles(".matexport-*.tmp").Any(), "An owned temporary file was left behind.");
    Console.WriteLine($"Installed publication check passed on {Environment.Version} with Telemetry " +
        $"{typeof(Client).Assembly.GetName().Version} and rename error {unavailableError?.ToString() ?? "none"}.");
}
finally
{
    directory.Delete(recursive: true);
}

MatFileWriter Open(string path)
{
    var writer = MatFileWriter.CreateNew(path, definitions);
    writer.AppendColumns(name, new double[] { 7 }, 1);
    Require(!File.Exists(path), "The destination was visible before publication.");
    return writer;
}

static void CheckFailure(MatFileWriter writer, int? unavailableError)
{
    var error = Expect(unavailableError.HasValue ? MatExportErrorCode.IoFailure : MatExportErrorCode.DestinationExists,
        () => writer.Complete());
    if (unavailableError.HasValue)
    {
        Require(error.InnerException?.InnerException is Win32Exception cause && cause.NativeErrorCode == unavailableError.Value,
            "Publication did not preserve the expected native error.");
    }
    Expect(MatExportErrorCode.InvalidState, () => writer.Complete());
    writer.Dispose();
    Require(writer.CleanupFailure is null, "Owned temporary cleanup failed.");
}

static MatExportException Expect(MatExportErrorCode code, Action action)
{
    try
    {
        action();
    }
    catch (MatExportException error) when (error.ErrorCode == code)
    {
        return error;
    }
    throw new InvalidOperationException($"Expected {code}.");
}

static void Require(bool condition, string message)
{
    if (!condition)
    {
        throw new InvalidOperationException(message);
    }
}
