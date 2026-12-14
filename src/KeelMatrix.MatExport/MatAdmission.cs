using PureHDF;

namespace KeelMatrix.MatExport;

internal static class MatAdmission
{
    private static readonly HashSet<string> Keywords = new(StringComparer.Ordinal)
    {
        "break", "case", "catch", "classdef", "continue", "else", "elseif", "end", "for", "function",
        "global", "if", "otherwise", "parfor", "persistent", "return", "spmd", "switch", "try", "while",
    };

    internal static Dictionary<string, Matrix> Declare(IReadOnlyList<MatMatrixDefinition> definitions, MatWriteOptions options)
    {
        if (options.MaxVariables is < 1 or > MatWriteOptions.VariableCeiling
            || options.MaxBlockBytes is < 1 or > MatWriteOptions.BlockCeiling
            || options.MaxPayloadBytes is < 1 or > MatWriteOptions.PayloadCeiling)
        {
            throw new MatExportException(MatExportErrorCode.LimitExceeded, "A configured limit is outside its supported range.");
        }

        int count = definitions.Count;
        if (count == 0)
        {
            throw new MatExportException(MatExportErrorCode.InvalidDeclaration, "Declare at least one matrix.");
        }

        if (count > options.MaxVariables)
        {
            throw new MatExportException(MatExportErrorCode.LimitExceeded, "The declaration exceeds the variable limit.");
        }

        var matrices = new Dictionary<string, Matrix>(count, StringComparer.Ordinal);
        long totalBytes = 0;
        for (int index = 0; index < count; index++)
        {
            MatMatrixDefinition definition = definitions[index];
            ArgumentNullException.ThrowIfNull(definition, nameof(definitions));
            if (!IsNameValid(definition.Name) || matrices.ContainsKey(definition.Name))
            {
                throw new MatExportException(MatExportErrorCode.InvalidName, "A matrix name is invalid, reserved, or duplicated.");
            }

            if (definition.Rows <= 0 || definition.Columns <= 0
                || definition.NumericType is not (MatNumericType.Double or MatNumericType.Single))
            {
                throw new MatExportException(MatExportErrorCode.InvalidDeclaration, "Use positive matrix dimensions and a supported numeric type.");
            }

            long columnBytes = (long)definition.Rows * (definition.NumericType == MatNumericType.Double ? sizeof(double) : sizeof(float));
            if (columnBytes > options.MaxBlockBytes)
            {
                throw new MatExportException(MatExportErrorCode.LimitExceeded, "A complete column exceeds the block limit.");
            }

            // Check the product against the remaining budget before multiplying.
            if (definition.Columns > (options.MaxPayloadBytes - totalBytes) / columnBytes)
            {
                throw new MatExportException(MatExportErrorCode.LimitExceeded, "The declaration exceeds the total payload limit.");
            }

            totalBytes += columnBytes * definition.Columns;
            matrices.Add(definition.Name, new Matrix(definition, MatOutput.CreateDataset(definition), columnBytes));
        }

        return matrices;
    }

    private static bool IsNameValid(string name)
    {
        if (name.Length is < 1 or > 63 || !char.IsAsciiLetter(name[0]) || Keywords.Contains(name))
        {
            return false;
        }

        foreach (char character in name.AsSpan(1))
        {
            if (!char.IsAsciiLetterOrDigit(character) && character != '_')
            {
                return false;
            }
        }

        return true;
    }

    internal sealed class Matrix(MatMatrixDefinition definition, H5Dataset dataset, long columnBytes)
    {
        internal MatMatrixDefinition Definition { get; } = definition;
        internal H5Dataset Dataset { get; } = dataset;
        internal long ColumnBytes { get; } = columnBytes;
        internal int WrittenColumns { get; set; }
    }
}
