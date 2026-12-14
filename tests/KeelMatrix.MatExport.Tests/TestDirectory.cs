namespace KeelMatrix.MatExport.Tests;

internal sealed class TestDirectory : IDisposable
{
    internal string Path { get; } = Directory.CreateTempSubdirectory("matexport-tests-").FullName;

    internal string Destination => System.IO.Path.Combine(Path, "test.mat");

    internal string[] TemporaryFiles => Directory.GetFiles(Path, ".matexport-*.tmp");

    public void Dispose() => Directory.Delete(Path, recursive: true);
}
