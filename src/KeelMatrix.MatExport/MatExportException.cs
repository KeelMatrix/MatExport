namespace KeelMatrix.MatExport;

/// <summary>An export failure with a stable error code.</summary>
public sealed class MatExportException : Exception
{
    internal MatExportException(
        MatExportErrorCode errorCode, string message, Exception? innerException = null, MatCleanupFailure? cleanupFailure = null)
        : base(message, innerException)
    {
        ErrorCode = errorCode;
        CleanupFailure = cleanupFailure;
    }

    /// <summary>Gets the category of the failure.</summary>
    public MatExportErrorCode ErrorCode { get; }

    /// <summary>Gets a cleanup failure during creation, when one occurred.</summary>
    public MatCleanupFailure? CleanupFailure { get; }
}

/// <summary>Categories of export failures.</summary>
public enum MatExportErrorCode
{
    /// <summary>The declaration has missing matrices, invalid dimensions, or an unsupported type.</summary>
    InvalidDeclaration = 0,

    /// <summary>A variable name is invalid, reserved, or duplicated.</summary>
    InvalidName = 1,

    /// <summary>An append does not match a declared variable, its type, or remaining complete columns.</summary>
    InvalidBlock = 2,

    /// <summary>A configured limit or operation exceeds the admitted range.</summary>
    LimitExceeded = 3,

    /// <summary>One or more declared columns have yet to be written.</summary>
    IncompleteFile = 4,

    /// <summary>The destination already exists.</summary>
    DestinationExists = 5,

    /// <summary>The writer is busy, faulted, or already completed.</summary>
    InvalidState = 6,

    /// <summary>The filesystem or file encoder could not carry out the operation.</summary>
    IoFailure = 7,
}

/// <summary>Describes a failure while cleaning up the writer's temporary output.</summary>
public sealed class MatCleanupFailure
{
    internal MatCleanupFailure(string temporaryFilePath, Exception exception)
    {
        TemporaryFilePath = temporaryFilePath;
        Exception = exception;
    }

    /// <summary>Gets the owned temporary file path. Treat it as caller-local information.</summary>
    public string TemporaryFilePath { get; }

    /// <summary>Gets the cleanup exception, which can include local filesystem details.</summary>
    public Exception Exception { get; }
}
