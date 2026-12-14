using PureHDF;
using PureHDF.Selections;

namespace KeelMatrix.MatExport;

internal static class MatOutput
{
    private const int HeaderSize = 128;

    internal static H5NativeWriter Begin(H5File file, Stream stream) =>
        file.BeginWrite(stream, new H5WriteOptions(DefaultStringLength: 6, UserBlockSize: 512, PreferCompactDatasetLayout: false));

    internal static H5Dataset CreateDataset(MatMatrixDefinition definition)
    {
        ulong[] dimensions = [(ulong)definition.Columns, (ulong)definition.Rows];
        bool isDouble = definition.NumericType == MatNumericType.Double;
        H5Dataset dataset = isDouble ? new H5Dataset<double[]>(dimensions) : new H5Dataset<float[]>(dimensions);
        dataset.Attributes["MATLAB_class"] = isDouble ? "double" : "single";
        return dataset;
    }

    internal static void Write<T>(H5NativeWriter writer, H5Dataset<T[]> dataset, T[] values, int rows, int firstColumn, int columns)
    {
        var selection = new HyperslabSelection(rank: 2, starts: [(ulong)firstColumn, 0], blocks: [(ulong)columns, (ulong)rows]);
        writer.Write(dataset, values, fileSelection: selection);
    }

    internal static void WriteHeader(Stream stream)
    {
        Span<byte> header = stackalloc byte[HeaderSize];
        header.Clear();
        header[..116].Fill((byte)' ');
        "MATLAB 7.3 MAT-file, Platform: .NET, Created by KeelMatrix.MatExport, HDF5 schema 0.5"u8.CopyTo(header);
        header[125] = 2;
        header[126] = (byte)'I';
        header[127] = (byte)'M';
        stream.Position = 0;
        stream.Write(header);
    }
}
