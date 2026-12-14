using static KeelMatrix.MatExport.Tests.AdmissionTests;

namespace KeelMatrix.MatExport.Tests;

public sealed class LifecycleTests
{
    private static readonly MatMatrixDefinition[] Definitions = [new("SyntheticPrivateMarker", 1, 1, MatNumericType.Double)];
    private const string Name = "SyntheticPrivateMarker";

    [Fact]
    public void ExistingFileAndDirectoryAreRejectedAndExistingBytesArePreserved()
    {
        using var directory = new TestDirectory();
        byte[] original = [1, 2, 3];
        File.WriteAllBytes(directory.Destination, original);
        AssertCode(MatExportErrorCode.DestinationExists, () => MatFileWriter.CreateNew(directory.Destination, Definitions));
        AssertCode(MatExportErrorCode.DestinationExists, () => MatFileWriter.CreateNew(directory.Path, Definitions));
        Assert.Equal(original, File.ReadAllBytes(directory.Destination));
        Assert.Empty(directory.TemporaryFiles);
    }

    [Fact]
    public void DestinationCreatedAtPublicationIsNeverReplaced()
    {
        using var directory = new TestDirectory();
        byte[] original = [1, 2, 3];
        int eligible = 0;
        var operations = new MatFileOperations
        {
            Publish = (source, destination) =>
            {
                File.WriteAllBytes(destination, original);
                AtomicMove.Publish(source, destination);
            },
            TrackPublication = () => eligible++,
        };
        using var writer = Open(directory, operations);
        Write(writer);
        AssertCode(MatExportErrorCode.DestinationExists, () => writer.Complete());
        AssertCode(MatExportErrorCode.InvalidState, () => writer.Complete());
        writer.Dispose();
        Assert.Equal(original, File.ReadAllBytes(directory.Destination));
        Assert.Empty(directory.TemporaryFiles);
        Assert.Equal(0, eligible);
    }

    [Fact]
    public void DirectoryCreatedAtPublicationIsPreserved()
    {
        using var directory = new TestDirectory();
        using var writer = Open(directory, new MatFileOperations
        {
            Publish = (source, destination) =>
            {
                Directory.CreateDirectory(destination);
                AtomicMove.Publish(source, destination);
            },
        });
        Write(writer);
        AssertCode(MatExportErrorCode.DestinationExists, () => writer.Complete());
        writer.Dispose();
        Assert.True(Directory.Exists(directory.Destination));
        Assert.Empty(directory.TemporaryFiles);
    }

    [Fact]
    public void DeepUnicodePathPublishesToTheDeclaredLocation()
    {
        using var directory = new TestDirectory();
        var name = new string('á', 110);
        var parent = Directory.CreateDirectory(Path.Combine(directory.Path, name, name)).FullName;
        var destination = Path.Combine(parent, "samples-數據.mat");
        using var writer = MatFileWriter.CreateNew(destination, Definitions);
        Write(writer);
        writer.Complete();

        Assert.True(File.Exists(destination));
        Assert.Single(Directory.EnumerateFileSystemEntries(parent));
    }

    [Fact]
    public async Task CompetingWritersHaveExactlyOneWinner()
    {
        using var directory = new TestDirectory();
        using var first = MatFileWriter.CreateNew(directory.Destination, Definitions);
        using var second = MatFileWriter.CreateNew(directory.Destination, Definitions);
        Write(first);
        Write(second);
        using var ready = new Barrier(2);

        Task<MatExportErrorCode?> Publish(MatFileWriter writer) => Task.Run(() =>
        {
            Assert.True(ready.SignalAndWait(TimeSpan.FromSeconds(10)));
            return Record.Exception(() => writer.Complete()) switch
            {
                null => (MatExportErrorCode?)null,
                MatExportException failure => failure.ErrorCode,
                Exception error => throw error,
            };
        });

        var outcomes = await Task.WhenAll(Publish(first), Publish(second));
        Assert.Single(outcomes, result => result is null);
        Assert.Single(outcomes, result => result == MatExportErrorCode.DestinationExists);
        first.Dispose();
        second.Dispose();
        Assert.True(File.Exists(directory.Destination));
        Assert.Empty(directory.TemporaryFiles);
    }

    [Fact]
    public void CanceledPreflightAndIncompleteCompletionCanBeRetried()
    {
        using var directory = new TestDirectory();
        using var writer = MatFileWriter.CreateNew(directory.Destination, Definitions);
        var canceled = new CancellationToken(canceled: true);
        Assert.Throws<OperationCanceledException>(() => writer.AppendColumns(Name, new double[] { 7 }, 1, canceled));
        AssertCode(MatExportErrorCode.IncompleteFile, () => writer.Complete());
        Write(writer);
        Assert.Throws<OperationCanceledException>(() => writer.Complete(canceled));
        Assert.False(File.Exists(directory.Destination));
        writer.Complete();
        AssertCode(MatExportErrorCode.InvalidState, () => writer.Complete());
        AssertCode(MatExportErrorCode.InvalidState, () => Write(writer));
        writer.Dispose();
        writer.Dispose();
        Assert.Throws<ObjectDisposedException>(() => Write(writer));
        Assert.Throws<ObjectDisposedException>(() => writer.Complete());
        Assert.True(File.Exists(directory.Destination));
    }

    [Theory]
    [InlineData("append")]
    [InlineData("finalize")]
    [InlineData("header")]
    [InlineData("flush")]
    [InlineData("move")]
    public void IoFailuresFaultAndNeverPublish(string phase)
    {
        using var directory = new TestDirectory();
        var injected = new IOException("SyntheticPrivateMarker with synthetic sample 7123456 and local path.");
        FaultStream? stream = null;
        var operations = new MatFileOperations
        {
            OpenTemporary = path => stream = new FaultStream(path),
            Publish = phase == "move" ? (_, _) => throw injected : AtomicMove.Publish,
        };
        using var writer = Open(directory, operations);
        if (phase != "append")
        {
            Write(writer);
        }

        stream!.OnWrite = phase switch
        {
            "append" or "finalize" => _ => throw injected,
            "header" => position => { if (position == 0) { throw injected; } }
            ,
            _ => null,
        };
        if (phase == "flush")
        {
            stream.OnFlush = () => throw injected;
        }

        Action operation = phase == "append" ? () => Write(writer) : () => writer.Complete();
        var error = AssertCode(MatExportErrorCode.IoFailure, operation);
        Assert.Same(injected, error.InnerException);
        Assert.DoesNotContain(Name, error.Message, StringComparison.Ordinal);
        Assert.DoesNotContain("7123456", error.Message, StringComparison.Ordinal);
        Assert.DoesNotContain(directory.Path, error.Message, StringComparison.Ordinal);
        AssertCode(MatExportErrorCode.InvalidState, () => Write(writer));
        AssertCode(MatExportErrorCode.InvalidState, () => writer.Complete());
        stream.OnWrite = null;
        stream.OnFlush = null;
        writer.Dispose();
        Assert.False(File.Exists(directory.Destination));
        Assert.Empty(directory.TemporaryFiles);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void CancellationDuringMutationFaultsTheWriter(bool complete)
    {
        using var directory = new TestDirectory();
        using var stop = new CancellationTokenSource();
        FaultStream? stream = null;
        using var writer = Open(directory, new MatFileOperations { OpenTemporary = path => stream = new FaultStream(path) });
        if (complete)
        {
            Write(writer);
            stream!.OnFlush = stop.Cancel;
            Assert.Throws<OperationCanceledException>(() => writer.Complete(stop.Token));
        }
        else
        {
            stream!.OnWrite = _ => stop.Cancel();
            Assert.Throws<OperationCanceledException>(() => writer.AppendColumns(Name, new double[] { 7 }, 1, stop.Token));
        }

        AssertCode(MatExportErrorCode.InvalidState, () => writer.Complete());
        writer.Dispose();
        Assert.Empty(Directory.EnumerateFileSystemEntries(directory.Path));
    }

    [Fact]
    public void CancellationAfterRenameStillSucceedsAndUsageIsEligibleOnce()
    {
        using var directory = new TestDirectory();
        using var stop = new CancellationTokenSource();
        int eligible = 0;
        var operations = new MatFileOperations
        {
            Publish = (source, destination) =>
            {
                AtomicMove.Publish(source, destination);
                stop.Cancel();
            },
            TrackPublication = () =>
            {
                if (File.Exists(directory.Destination))
                {
                    eligible++;
                }

                throw new IOException("Simulated telemetry unavailability.");
            },
        };
        using var writer = Open(directory, operations);
        AssertCode(MatExportErrorCode.IncompleteFile, () => writer.Complete());
        Write(writer);
        Assert.Equal(0, eligible);
        writer.Complete(stop.Token);
        AssertCode(MatExportErrorCode.InvalidState, () => writer.Complete());
        Assert.True(File.Exists(directory.Destination));
        Assert.Equal(1, eligible);
    }

    [Fact]
    public void AbandonDeletesOnlyItsOwnFileAndReportsCleanupFailure()
    {
        using var directory = new TestDirectory();
        string unrelated = Path.Combine(directory.Path, ".matexport-unrelated.tmp");
        File.WriteAllText(unrelated, "unrelated");
        var cleanupError = new IOException("Synthetic deletion failure.");
        var operations = new MatFileOperations { DeleteTemporary = _ => throw cleanupError };
        using var writer = Open(directory, operations);
        var owned = Assert.Single(directory.TemporaryFiles, path => path != unrelated);
        writer.Dispose();
        var failure = Assert.IsType<MatCleanupFailure>(writer.CleanupFailure);
        Assert.Equal(owned, failure.TemporaryFilePath);
        Assert.Same(cleanupError, failure.Exception);
        writer.Dispose();
        Assert.Same(failure, writer.CleanupFailure);
        Assert.True(File.Exists(owned));
        Assert.Equal("unrelated", File.ReadAllText(unrelated));
        Assert.False(File.Exists(directory.Destination));

        using var working = MatFileWriter.CreateNew(directory.Destination, Definitions);
        var normalTemporary = Assert.Single(directory.TemporaryFiles, path => path != unrelated && path != owned);
        working.Dispose();
        Assert.False(File.Exists(normalTemporary));
        Assert.True(File.Exists(owned));
    }

    [Fact]
    public void CreationFailureReportsCleanupWithoutMaskingOriginalError()
    {
        using var directory = new TestDirectory();
        var writeError = new IOException("Synthetic open initialization failure.");
        var cleanupError = new UnauthorizedAccessException("Synthetic deletion failure.");
        var operations = new MatFileOperations
        {
            OpenTemporary = path => new FaultStream(path) { OnWrite = _ => throw writeError },
            DeleteTemporary = _ => throw cleanupError,
        };
        var failure = AssertCode(MatExportErrorCode.IoFailure, () => Open(directory, operations));
        Assert.Same(writeError, failure.InnerException);
        var cleanup = Assert.IsType<MatCleanupFailure>(failure.CleanupFailure);
        Assert.Same(cleanupError, cleanup.Exception);
        Assert.Equal(Assert.Single(directory.TemporaryFiles), cleanup.TemporaryFilePath);
        Assert.False(File.Exists(directory.Destination));
    }

    [Fact]
    public void FailedExclusiveOpenDoesNotDeleteAnUnownedFile()
    {
        using var directory = new TestDirectory();
        var operations = new MatFileOperations
        {
            OpenTemporary = path =>
            {
                File.WriteAllText(path, "unowned");
                return File.Open(path, FileMode.CreateNew);
            },
        };
        var failure = AssertCode(MatExportErrorCode.IoFailure, () => Open(directory, operations));
        Assert.Null(failure.CleanupFailure);
        Assert.Equal("unowned", File.ReadAllText(Assert.Single(directory.TemporaryFiles)));
    }

    [Fact]
    public async Task OverlappingOperationsAreRejectedUntilTheCurrentOperationFinishes()
    {
        using var directory = new TestDirectory();
        using var started = new ManualResetEventSlim();
        using var resume = new ManualResetEventSlim();
        var operations = new MatFileOperations
        {
            Publish = (source, destination) =>
            {
                started.Set();
                Assert.True(resume.Wait(TimeSpan.FromSeconds(10)));
                AtomicMove.Publish(source, destination);
            },
        };
        using var writer = Open(directory, operations);
        Write(writer);
        Task completion = Task.Run(() => writer.Complete());
        try
        {
            Assert.True(started.Wait(TimeSpan.FromSeconds(10)));
            AssertCode(MatExportErrorCode.InvalidState, () => writer.Complete());
            AssertCode(MatExportErrorCode.InvalidState, () => writer.Dispose());
            AssertCode(MatExportErrorCode.InvalidState, () => Write(writer));
        }
        finally
        {
            resume.Set();
            await completion;
        }

        Assert.True(File.Exists(directory.Destination));
    }

    private static MatFileWriter Open(TestDirectory directory, MatFileOperations operations) =>
        MatFileWriter.CreateNew(directory.Destination, Definitions, options: null, operations);

    private static void Write(MatFileWriter writer) => writer.AppendColumns(Name, new double[] { 7123456 }, 1);

    private sealed class FaultStream(string path) : FileStream(path, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None)
    {
        internal Action<long>? OnWrite { get; set; }
        internal Action? OnFlush { get; set; }

        public override void Write(ReadOnlySpan<byte> buffer)
        {
            OnWrite?.Invoke(Position);
            base.Write(buffer);
        }

        public override void Write(byte[] array, int offset, int count)
        {
            OnWrite?.Invoke(Position);
            base.Write(array, offset, count);
        }

        public override void WriteByte(byte value)
        {
            OnWrite?.Invoke(Position);
            base.WriteByte(value);
        }

        public override void Flush()
        {
            OnFlush?.Invoke();
            base.Flush();
        }
    }
}
