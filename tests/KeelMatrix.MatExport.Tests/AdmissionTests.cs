namespace KeelMatrix.MatExport.Tests;

public sealed class AdmissionTests
{
    [Theory]
    [InlineData("")]
    [InlineData("_name")]
    [InlineData("9name")]
    [InlineData("a-b")]
    [InlineData("a/b")]
    [InlineData("a.b")]
    [InlineData("a name")]
    [InlineData("a\n")]
    [InlineData("a\0")]
    [InlineData("αname")]
    [InlineData("aé")]
    [InlineData("break")]
    [InlineData("case")]
    [InlineData("catch")]
    [InlineData("classdef")]
    [InlineData("continue")]
    [InlineData("else")]
    [InlineData("elseif")]
    [InlineData("end")]
    [InlineData("for")]
    [InlineData("function")]
    [InlineData("global")]
    [InlineData("if")]
    [InlineData("otherwise")]
    [InlineData("parfor")]
    [InlineData("persistent")]
    [InlineData("return")]
    [InlineData("spmd")]
    [InlineData("switch")]
    [InlineData("try")]
    [InlineData("while")]
    public void RejectsInvalidNamesWithoutOpeningOutput(string name) => Reject(
        MatExportErrorCode.InvalidName, [new(name, 1, 1, MatNumericType.Double)]);

    [Fact]
    public void NamesAreOrdinalAndHaveAProductSpecificLengthLimit()
    {
        string longName = "M" + new string('0', 61) + "_";
        Reject(MatExportErrorCode.InvalidName, [new(longName + "x", 1, 1, MatNumericType.Single)]);
        Reject(MatExportErrorCode.InvalidName, [new("M", 1, 1, MatNumericType.Single), new("M", 1, 1, MatNumericType.Double)]);
        using var directory = new TestDirectory();
        using var writer = MatFileWriter.CreateNew(directory.Destination,
        [
            new(longName, 1, 1, MatNumericType.Single), new("While", 1, 1, MatNumericType.Double), new("WHILE", 1, 1, MatNumericType.Single),
        ]);
        writer.AppendColumns(longName, new float[] { 1 }, 1);
        writer.AppendColumns("While", new double[] { 2 }, 1);
        writer.AppendColumns("WHILE", new float[] { 3 }, 1);
        writer.Complete();
    }

    [Theory]
    [InlineData(0, 1, MatNumericType.Double)]
    [InlineData(1, 0, MatNumericType.Single)]
    [InlineData(-1, 1, MatNumericType.Single)]
    [InlineData(1, -1, MatNumericType.Double)]
    [InlineData(1, 1, (MatNumericType)42)]
    public void RejectsInvalidDeclarations(int rows, int columns, MatNumericType type) =>
        Reject(MatExportErrorCode.InvalidDeclaration, [new("A", rows, columns, type)]);

    [Fact]
    public void RejectsMissingDeclarationsAndNullArguments()
    {
        Reject(MatExportErrorCode.InvalidDeclaration, []);
        using var directory = new TestDirectory();
        Assert.Throws<ArgumentNullException>(() => MatFileWriter.CreateNew(null!, []));
        Assert.Throws<ArgumentNullException>(() => MatFileWriter.CreateNew(directory.Destination, null!));
        Assert.Throws<ArgumentNullException>(() => MatFileWriter.CreateNew(directory.Destination, [null!]));
        Assert.Throws<ArgumentNullException>(() => new MatMatrixDefinition(null!, 1, 1, MatNumericType.Single));
        Assert.Empty(Directory.EnumerateFileSystemEntries(directory.Path));
    }

    [Theory]
    [InlineData(0, 8, 8)]
    [InlineData(65, 8, 8)]
    [InlineData(1, 0, 8)]
    [InlineData(1, 8388609, 8)]
    [InlineData(1, 8, 0)]
    [InlineData(1, 8, 68719476737L)]
    public void RejectsOptionsOutsideHardCeilings(int variables, int block, long total) =>
        Reject(MatExportErrorCode.LimitExceeded, [new("A", 1, 1, MatNumericType.Double)], new(variables, block, total));

    [Fact]
    public void RejectsOversizedDeclarationsWithoutOverflow()
    {
        Reject(MatExportErrorCode.LimitExceeded, [new("A", int.MaxValue, int.MaxValue, MatNumericType.Double)]);
        Reject(MatExportErrorCode.LimitExceeded, [new("A", 4, int.MaxValue, MatNumericType.Double), new("B", 1, 9, MatNumericType.Single)]);
        Reject(MatExportErrorCode.LimitExceeded, [new("A", 2, 1, MatNumericType.Double)], new(maxBlockBytes: 15));
        Reject(MatExportErrorCode.LimitExceeded, [new("A", 2, 1, MatNumericType.Double)], new(maxPayloadBytes: 15));
        Reject(MatExportErrorCode.LimitExceeded,
            [new("A", 1, 1, MatNumericType.Double), new("B", 1, 1, MatNumericType.Single)], new(maxVariables: 1));
        Reject(MatExportErrorCode.LimitExceeded, Enumerable.Range(0, 65).Select(n => new MatMatrixDefinition($"A{n}", 1, 1, MatNumericType.Double)).ToArray());
    }

    [Fact]
    public void HardBoundaryDeclarationsReachExclusiveOpen()
    {
        using var directory = new TestDirectory();
        var marker = new IOException("Stop before file allocation.");
        var operations = new MatFileOperations { OpenTemporary = _ => throw marker };
        var definitions = Enumerable.Range(0, 64)
            .Select(index => new MatMatrixDefinition($"A{index}", 1_048_576, 128, MatNumericType.Double))
            .ToArray();

        var failure = AssertCode(MatExportErrorCode.IoFailure,
            () => MatFileWriter.CreateNew(directory.Destination, definitions, null, operations));
        Assert.Same(marker, failure.InnerException);
        definitions[63] = new("A63", 1_048_576, 129, MatNumericType.Double);
        Reject(MatExportErrorCode.LimitExceeded, definitions);
        definitions[63] = new("A63", 1_048_577, 1, MatNumericType.Double);
        Reject(MatExportErrorCode.LimitExceeded, definitions);
        Assert.Empty(Directory.EnumerateFileSystemEntries(directory.Path));
    }

    [Fact]
    public void ExactLoweredLimitsSucceedAndRejectedBlocksDoNotAdvance()
    {
        using var directory = new TestDirectory();
        using var writer = MatFileWriter.CreateNew(directory.Destination,
            [new("A", 2, 3, MatNumericType.Single)], new(maxVariables: 1, maxBlockBytes: 16, maxPayloadBytes: 24));

        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("a", new float[2], 1));
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", new double[2], 1));
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", new float[1], 1));
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", new float[3], 1));
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", ReadOnlySpan<float>.Empty, 0));
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", ReadOnlySpan<float>.Empty, -1));
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", new float[8], 4));
        AssertCode(MatExportErrorCode.LimitExceeded, () => writer.AppendColumns("A", new float[6], 3));
        Assert.Throws<ArgumentNullException>(() => writer.AppendColumns(null!, new float[2], 1));
        writer.AppendColumns("A", new float[] { 1, 2, 3, 4 }, 2);
        AssertCode(MatExportErrorCode.InvalidBlock, () => writer.AppendColumns("A", new float[4], 2));
        AssertCode(MatExportErrorCode.IncompleteFile, () => writer.Complete());
        Assert.False(File.Exists(directory.Destination));
        writer.AppendColumns("A", new float[] { 5, 6 }, 1);
        writer.Complete();
        Assert.True(File.Exists(directory.Destination));
        Assert.Empty(directory.TemporaryFiles);
    }

    internal static MatExportException AssertCode(MatExportErrorCode code, Action action)
    {
        var error = Assert.Throws<MatExportException>(action);
        Assert.Equal(code, error.ErrorCode);
        return error;
    }

    private static void Reject(MatExportErrorCode code, MatMatrixDefinition[] definitions, MatWriteOptions? options = null)
    {
        using var directory = new TestDirectory();
        bool opened = false;
        var operations = new MatFileOperations { OpenTemporary = _ => { opened = true; throw new IOException(); } };
        AssertCode(code, () => MatFileWriter.CreateNew(directory.Destination, definitions, options, operations));
        Assert.False(opened);
        Assert.Empty(Directory.EnumerateFileSystemEntries(directory.Path));
    }
}
