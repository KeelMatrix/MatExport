namespace KeelMatrix.MatExport;

internal sealed class MatFileOperations
{
    internal Func<string, Stream> OpenTemporary { get; init; } =
        path => new FileStream(path, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None);

    internal Action<string, string> Publish { get; init; } = AtomicMove.Publish;

    internal Action<string> DeleteTemporary { get; init; } = File.Delete;

    internal Action TrackPublication { get; init; } = MatUsage.TrackPublication;
}
