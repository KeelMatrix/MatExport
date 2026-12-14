#:property PublishAot=false
#:property RestorePackagesWithLockFile=false

using System.IO.Compression;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;

const string id = "KeelMatrix.MatExport";
string version = args[1];
string sha = args[2];
string stem = Path.Combine(args[0], $"{id}.{version}");
using var package = ZipFile.OpenRead(stem + ".nupkg");
using var symbols = ZipFile.OpenRead(stem + ".snupkg");
using var binary = ReadEntry(package, $"lib/net8.0/{id}.dll");
using var pdb = ReadEntry(symbols, $"lib/net8.0/{id}.pdb");
using var pe = new PEReader(binary, PEStreamOptions.LeaveOpen);
using var metadata = MetadataReaderProvider.FromPortablePdbStream(pdb, MetadataStreamOptions.LeaveOpen);
var reader = metadata.GetMetadataReader();
var pdbId = new BlobContentId(reader.DebugMetadataHeader!.Id);
var codeViewEntry = pe.ReadDebugDirectory().Single(entry => entry.Type == DebugDirectoryEntryType.CodeView);
var codeView = pe.ReadCodeViewDebugDirectoryData(codeViewEntry);
if (pdbId.Guid != codeView.Guid || pdbId.Stamp != codeViewEntry.Stamp || codeView.Age != 1
    || Path.GetFileName(codeView.Path) != $"{id}.pdb")
{
    throw new InvalidDataException("The assembly does not point to the packaged portable PDB.");
}

var sourceLinkKind = new Guid("cc110556-a091-4d38-9fec-25ab9a351a6a");
var sourceLinkEntry = reader.CustomDebugInformation.Select(reader.GetCustomDebugInformation)
    .Single(entry => reader.GetGuid(entry.Kind) == sourceLinkKind);
using var sourceLink = JsonDocument.Parse(reader.GetBlobBytes(sourceLinkEntry.Value));
string sourcePrefix = $"https://raw.githubusercontent.com/KeelMatrix/MatExport/{sha}/";
if (!reader.Documents.All(handle => reader.GetString(reader.GetDocument(handle).Name).StartsWith("/_/", StringComparison.Ordinal))
    || !sourceLink.RootElement.GetProperty("documents").EnumerateObject().Any()
    || !sourceLink.RootElement.GetProperty("documents").EnumerateObject()
        .All(entry => entry.Name.StartsWith("/_/", StringComparison.Ordinal)
            && entry.Value.GetString()!.StartsWith(sourcePrefix, StringComparison.Ordinal)))
{
    throw new InvalidDataException("The PDB source mapping does not match the commit.");
}

var assembly = pe.GetMetadataReader();
if (assembly.GetAssemblyDefinition().Version.ToString() != version + ".0"
    || ReadVersion(assembly, "AssemblyFileVersionAttribute") != version + ".0"
    || ReadVersion(assembly, "AssemblyInformationalVersionAttribute") != $"{version}+{sha}")
{
    throw new InvalidDataException("Assembly, file, or informational version differs from the package version and commit.");
}
Console.WriteLine($"Assembly and file versions: {version}.0. Informational version: {version}+{sha}. Portable PDB and SourceLink match.");

static string? ReadVersion(MetadataReader reader, string name)
{
    foreach (var handle in reader.GetAssemblyDefinition().GetCustomAttributes())
    {
        var attribute = reader.GetCustomAttribute(handle);
        if (attribute.Constructor.Kind != HandleKind.MemberReference)
        {
            continue;
        }

        var constructor = reader.GetMemberReference((MemberReferenceHandle)attribute.Constructor);
        if (constructor.Parent.Kind != HandleKind.TypeReference)
        {
            continue;
        }

        var type = reader.GetTypeReference((TypeReferenceHandle)constructor.Parent);
        if (reader.GetString(type.Namespace) == "System.Reflection" && reader.GetString(type.Name) == name)
        {
            var value = reader.GetBlobReader(attribute.Value);
            if (value.ReadUInt16() == 1)
            {
                return value.ReadSerializedString();
            }
        }
    }

    return null;
}

static MemoryStream ReadEntry(ZipArchive archive, string name)
{
    using Stream input = archive.GetEntry(name)?.Open() ?? throw new InvalidDataException($"Missing archive entry {name}.");
    var copy = new MemoryStream();
    input.CopyTo(copy);
    copy.Position = 0;
    return copy;
}
