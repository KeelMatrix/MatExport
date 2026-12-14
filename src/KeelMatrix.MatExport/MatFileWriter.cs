using System.Reflection;
using PureHDF;

namespace KeelMatrix.MatExport;

/// <summary>Writes declared dense single or double matrices in sequential blocks of complete columns.</summary>
/// <remarks>
/// Each instance allows one operation at a time. The caller must provide a trusted local parent directory.
/// A successful completion publishes a new file without replacing an existing destination.
/// Disposing an incomplete or faulted writer abandons its temporary file.
/// </remarks>
public sealed class MatFileWriter : IDisposable
{
    private static readonly MatFileOperations DefaultOperations = new();

    private readonly string destination;
    private readonly string temporary;
    private readonly Dictionary<string, MatAdmission.Matrix> matrices;
    private readonly int maxBlockBytes;
    private readonly MatFileOperations operations;
    private Stream? stream;
    private H5NativeWriter? writer;
    private int busy;
    private State state;

    private MatFileWriter(
        string destination, string temporary, Dictionary<string, MatAdmission.Matrix> matrices,
        int maxBlockBytes, MatFileOperations operations)
    {
        this.destination = destination;
        this.temporary = temporary;
        this.matrices = matrices;
        this.maxBlockBytes = maxBlockBytes;
        this.operations = operations;
    }

    /// <summary>Gets the caller-local cleanup failure, if any. This remains readable after disposal.</summary>
    public MatCleanupFailure? CleanupFailure { get; private set; }

    /// <summary>Admits all matrix definitions and opens an exclusively created sibling temporary file.</summary>
    /// <param name="path">The path to the new MAT file. Its parent must be a trusted local directory.</param>
    /// <param name="matrices">One or more matrices with unique, case-sensitive names and positive dimensions.</param>
    /// <param name="options">Optional limits. Defaults are 64 variables, 8 MiB per block, and 64 GiB total numeric payload.</param>
    /// <returns>A writer for the declared matrices.</returns>
    /// <exception cref="ArgumentNullException">The path, matrix list, or one of its elements is null.</exception>
    /// <exception cref="MatExportException">Admission fails, the destination exists, or the temporary file cannot be opened.</exception>
    public static MatFileWriter CreateNew(string path, IReadOnlyList<MatMatrixDefinition> matrices, MatWriteOptions? options = null) =>
        CreateNew(path, matrices, options, DefaultOperations);

    internal static MatFileWriter CreateNew(
        string path, IReadOnlyList<MatMatrixDefinition> matrices, MatWriteOptions? options, MatFileOperations operations)
    {
        ArgumentNullException.ThrowIfNull(path);
        ArgumentNullException.ThrowIfNull(matrices);
        options ??= new MatWriteOptions();
        var admitted = MatAdmission.Declare(matrices, options);
        var file = new H5File();
        foreach (var matrix in admitted.Values)
        {
            file[matrix.Definition.Name] = matrix.Dataset;
        }

        MatFileWriter? result = null;
        try
        {
            string destination = Path.GetFullPath(path);
            ThrowIfDestinationExists(destination);
            string? directory = Path.GetDirectoryName(destination);
            if (directory is null || Path.GetFileName(destination).Length == 0)
            {
                throw new IOException("A destination filename is required.");
            }

            string temporary = Path.Combine(directory, $".matexport-{Guid.NewGuid():N}.tmp");
            result = new MatFileWriter(destination, temporary, admitted, options.MaxBlockBytes, operations);
            result.stream = operations.OpenTemporary(temporary);
            result.writer = MatOutput.Begin(file, result.stream);
            return result;
        }
        catch (Exception exception)
        {
            if (result?.stream is not null)
            {
                result.Cleanup();
            }

            if (exception is ArgumentException or NotSupportedException || IsIoFailure(exception))
            {
                throw new MatExportException(MatExportErrorCode.IoFailure, "Could not create the temporary MAT file.", Unwrap(exception), result?.CleanupFailure);
            }

            throw;
        }
    }

#pragma warning disable RS0026 // Both numeric overloads intentionally share the same optional cancellation token.
    /// <summary>Appends consecutive double-precision columns in column-major order.</summary>
    /// <param name="name">The exact declared matrix name.</param>
    /// <param name="values">Exactly rows × columnCount elements. Keep the underlying buffer unchanged until return.</param>
    /// <param name="columnCount">The positive number of complete columns to append.</param>
    /// <param name="cancellationToken">Checked before and after the write. A blocking OS operation may run to completion.</param>
    /// <exception cref="ArgumentNullException">The name is null.</exception>
    /// <exception cref="ObjectDisposedException">The writer was disposed.</exception>
    /// <exception cref="OperationCanceledException">Cancellation was observed.</exception>
    /// <exception cref="MatExportException">The block or state is invalid, a limit was exceeded, or the write failed.</exception>
    public void AppendColumns(string name, ReadOnlySpan<double> values, int columnCount, CancellationToken cancellationToken = default) =>
        Append(name, values, columnCount, cancellationToken);

    /// <summary>Appends consecutive single-precision columns in column-major order.</summary>
    /// <inheritdoc cref="AppendColumns(string, ReadOnlySpan{double}, int, CancellationToken)" path="/*[not(self::summary)]" />
    public void AppendColumns(string name, ReadOnlySpan<float> values, int columnCount, CancellationToken cancellationToken = default) =>
        Append(name, values, columnCount, cancellationToken);

#pragma warning restore RS0026

    private void Append<T>(string name, ReadOnlySpan<T> values, int columnCount, CancellationToken cancellationToken)
    {
        Enter();
        try
        {
            RequireOpen();
            ArgumentNullException.ThrowIfNull(name);
            if (!matrices.TryGetValue(name, out var matrix) || matrix.Dataset is not H5Dataset<T[]> dataset
                || columnCount <= 0 || columnCount > matrix.Definition.Columns - matrix.WrittenColumns)
            {
                throw new MatExportException(MatExportErrorCode.InvalidBlock, "The block does not match the declared matrix or remaining columns.");
            }

            long elements = (long)matrix.Definition.Rows * columnCount;
            if (columnCount > maxBlockBytes / matrix.ColumnBytes)
            {
                throw new MatExportException(MatExportErrorCode.LimitExceeded, "The block exceeds the numeric byte limit.");
            }

            if (values.Length != elements)
            {
                throw new MatExportException(MatExportErrorCode.InvalidBlock, "Supply exactly one value for each element in the declared columns.");
            }

            cancellationToken.ThrowIfCancellationRequested();
            T[] block = values.ToArray();
            cancellationToken.ThrowIfCancellationRequested();
            try
            {
                MatOutput.Write(writer!, dataset, block, matrix.Definition.Rows, matrix.WrittenColumns, columnCount);
                cancellationToken.ThrowIfCancellationRequested();
                matrix.WrittenColumns += columnCount;
            }
            catch (Exception exception)
            {
                state = State.Faulted;
                if (IsIoFailure(exception))
                {
                    throw new MatExportException(MatExportErrorCode.IoFailure, "Could not write the matrix block.", Unwrap(exception));
                }

                throw;
            }
        }
        finally
        {
            Exit();
        }
    }

    /// <summary>Finalizes the file and publishes it with an atomic no-overwrite rename.</summary>
    /// <param name="cancellationToken">Checked before finalization and immediately before publication.</param>
    /// <remarks>
    /// An incomplete file can receive further appends. Cancellation after publication cannot retract success.
    /// Publication requires a filesystem that supports exclusive rename. If it is unavailable, completion fails with
    /// <see cref="MatExportErrorCode.IoFailure"/> and the destination is left alone.
    /// An I/O fault or cancellation after finalization starts requires disposal and a new writer.
    /// </remarks>
    /// <exception cref="ObjectDisposedException">The writer was disposed.</exception>
    /// <exception cref="OperationCanceledException">Cancellation was observed before publication.</exception>
    /// <exception cref="MatExportException">The file is incomplete, the writer state is invalid, or publication fails.</exception>
    public void Complete(CancellationToken cancellationToken = default)
    {
        Enter();
        try
        {
            RequireOpen();
            cancellationToken.ThrowIfCancellationRequested();
            if (matrices.Values.Any(matrix => matrix.WrittenColumns != matrix.Definition.Columns))
            {
                throw new MatExportException(MatExportErrorCode.IncompleteFile, "Write all declared columns before completing the file.");
            }

            try
            {
                FinalizeHdf();
                MatOutput.WriteHeader(stream!);
                stream!.Flush();
                CloseStream();
                cancellationToken.ThrowIfCancellationRequested();
                operations.Publish(temporary, destination);
            }
            catch (Exception exception)
            {
                state = State.Faulted;
                if (IsIoFailure(exception))
                {
                    throw new MatExportException(MatExportErrorCode.IoFailure, "Could not finalize or publish the MAT file.", Unwrap(exception));
                }

                throw;
            }

            state = State.Completed;
            try
            {
                operations.TrackPublication();
            }
            catch (Exception)
            {
                // Publication is already committed. Telemetry cannot change its result.
            }
        }
        finally
        {
            Exit();
        }
    }

    /// <summary>Closes the writer and attempts to remove any unpublished temporary file it owns.</summary>
    /// <remarks>Cleanup failures are recorded in <see cref="CleanupFailure"/>. Calling again after disposal has no effect.</remarks>
    /// <exception cref="MatExportException">An operation is already in progress.</exception>
    public void Dispose()
    {
        Enter();
        try
        {
            if (state is State.Open or State.Faulted)
            {
                Cleanup();
            }

            state = State.Disposed;
        }
        finally
        {
            Exit();
        }
    }

    private static void ThrowIfDestinationExists(string path)
    {
        try
        {
            File.GetAttributes(path);
        }
        catch (FileNotFoundException)
        {
            return;
        }
        catch (DirectoryNotFoundException)
        {
            return;
        }

        throw new MatExportException(MatExportErrorCode.DestinationExists, "The destination already exists.");
    }

    private void Cleanup()
    {
        AttemptCleanup(FinalizeHdf);
        AttemptCleanup(CloseStream);
        AttemptCleanup(() => operations.DeleteTemporary(temporary));
    }

    private void AttemptCleanup(Action action)
    {
        try
        {
            action();
        }
        catch (Exception exception)
        {
            Exception failure = CleanupFailure is null
                ? Unwrap(exception)
                : new AggregateException(CleanupFailure.Exception, Unwrap(exception));
            CleanupFailure = new MatCleanupFailure(temporary, failure);
        }
    }

    private void FinalizeHdf()
    {
        H5NativeWriter? current = writer;
        writer = null;
        current?.Dispose();
    }

    private void CloseStream()
    {
        Stream? current = stream;
        stream = null;
        current?.Dispose();
    }

    private static Exception Unwrap(Exception exception) =>
        exception is TargetInvocationException { InnerException: { } inner } ? Unwrap(inner) : exception;

    private static bool IsIoFailure(Exception exception) => Unwrap(exception) is IOException or UnauthorizedAccessException;

    private void RequireOpen()
    {
        ObjectDisposedException.ThrowIf(state == State.Disposed, this);
        if (state != State.Open)
        {
            throw new MatExportException(MatExportErrorCode.InvalidState, "The writer no longer accepts operations.");
        }
    }

    private void Enter()
    {
        if (Interlocked.Exchange(ref busy, 1) != 0)
        {
            throw new MatExportException(MatExportErrorCode.InvalidState, "An operation is already in progress on this writer.");
        }
    }

    private void Exit() => Volatile.Write(ref busy, 0);

    private enum State { Open, Completed, Faulted, Disposed }
}
