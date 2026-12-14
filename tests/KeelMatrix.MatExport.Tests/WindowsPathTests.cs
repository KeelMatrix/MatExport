using static KeelMatrix.MatExport.Tests.AdmissionTests;

namespace KeelMatrix.MatExport.Tests;

public sealed class WindowsPathTests
{
    public static IEnumerable<object[]> LocalPaths()
    {
        foreach (string prefix in new[] { "", @"\\?\", @"\??\" })
        {
            foreach (string ending in new[] { "", ".", " " })
            {
                yield return [prefix, 150, false, ending];
                foreach (int length in new[] { 259, 260, 290 })
                {
                    yield return [prefix, length, false, ending];
                    yield return [prefix, length, true, ending];
                }
            }
        }
    }

    [Theory]
    [MemberData(nameof(LocalPaths))]
    public void WindowsLocalPathKeepsItsIdentityThroughPublication(string prefix, int length, bool longParent, string ending)
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }

        using var directory = new TestDirectory();
        string parent = prefix + directory.Path;
        string leaf = "samples.mat" + ending;
        int padding = length - parent.Length - leaf.Length - 1;
        if (longParent)
        {
            parent = Path.Combine(parent, new string('p', padding - 1));
            Directory.CreateDirectory(parent);
        }
        else
        {
            leaf = new string('n', padding) + leaf;
        }

        string path = Path.Combine(parent, leaf);
        Assert.Equal(length, path.Length);
        MatMatrixDefinition[] definitions = [new("X", 1, 1, MatNumericType.Double)];
        byte[] marker = [13, 27, 45];

        File.WriteAllBytes(path, marker);
        AssertCode(MatExportErrorCode.DestinationExists, () => MatFileWriter.CreateNew(path, definitions));
        Assert.Equal(marker, File.ReadAllBytes(path));
        File.Delete(path);
        Directory.CreateDirectory(path);
        AssertCode(MatExportErrorCode.DestinationExists, () => MatFileWriter.CreateNew(path, definitions));
        Directory.Delete(path);
        Assert.Empty(Directory.GetFileSystemEntries(parent));

        using (var writer = MatFileWriter.CreateNew(path, definitions))
        {
            writer.AppendColumns("X", new double[] { 7 }, 1);
            Assert.False(File.Exists(path));
            File.WriteAllBytes(path, marker);
            AssertCode(MatExportErrorCode.DestinationExists, () => writer.Complete());
        }
        Assert.Equal(marker, File.ReadAllBytes(path));
        Assert.Single(Directory.GetFileSystemEntries(parent));
        File.Delete(path);

        using (var writer = MatFileWriter.CreateNew(path, definitions))
        {
            writer.AppendColumns("X", new double[] { 7 }, 1);
            Directory.CreateDirectory(path);
            AssertCode(MatExportErrorCode.DestinationExists, () => writer.Complete());
        }
        Assert.True(Directory.Exists(path));
        Assert.Single(Directory.GetFileSystemEntries(parent));
        Directory.Delete(path);

        using (var writer = MatFileWriter.CreateNew(path, definitions))
        {
            writer.AppendColumns("X", new double[] { 7 }, 1);
            Assert.False(File.Exists(path));
            Assert.Single(Directory.GetFiles(parent, ".matexport-*.tmp"));
            writer.Complete();
        }
        byte[] result = File.ReadAllBytes(path);
        Assert.Equal(new byte[] { 0x89, 0x48, 0x44, 0x46, 0x0D, 0x0A, 0x1A, 0x0A }, result[512..520]);
        Assert.Single(Directory.GetFileSystemEntries(parent));
        File.Delete(path);
    }
}
