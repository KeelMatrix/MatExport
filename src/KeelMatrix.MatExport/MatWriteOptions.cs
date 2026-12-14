namespace KeelMatrix.MatExport;

/// <summary>Sets lower admission limits for a writer. Each limit must be positive.</summary>
public sealed class MatWriteOptions
{
    internal const int VariableCeiling = 64;
    internal const int BlockCeiling = 8 * 1024 * 1024;
    internal const long PayloadCeiling = 64L * 1024 * 1024 * 1024;

    /// <summary>Creates limits that are checked when opening a writer.</summary>
    /// <param name="maxVariables">Maximum declared variables, up to 64.</param>
    /// <param name="maxBlockBytes">Maximum numeric bytes in a block, up to 8 MiB. A complete column must fit.</param>
    /// <param name="maxPayloadBytes">Maximum total declared numeric bytes, up to 64 GiB.</param>
    public MatWriteOptions(
        int maxVariables = VariableCeiling,
        int maxBlockBytes = BlockCeiling,
        long maxPayloadBytes = PayloadCeiling)
    {
        MaxVariables = maxVariables;
        MaxBlockBytes = maxBlockBytes;
        MaxPayloadBytes = maxPayloadBytes;
    }

    /// <summary>Gets the maximum number of declared variables.</summary>
    public int MaxVariables { get; }

    /// <summary>Gets the maximum numeric bytes per append.</summary>
    public int MaxBlockBytes { get; }

    /// <summary>Gets the maximum total declared numeric bytes.</summary>
    public long MaxPayloadBytes { get; }
}
