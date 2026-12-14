"""Validate package metadata, release state, and the produced NuGet archives."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from release_documents import require, validate_release

ID = "KeelMatrix.MatExport"
URL = "https://github.com/KeelMatrix/MatExport"
NOTICES = {"LICENSE", "PRIVACY.md", "SECURITY.md", "THIRD-PARTY-NOTICES.md"}


def package_tags(value):
    tags = re.split(r"[;\s]+", value.strip())
    sentinels = sorted(tag for tag in tags if tag.lower().startswith("keelmatrix-"))
    require(sentinels == ["keelmatrix-primary", "keelmatrix-public-product"],
            "Expected exactly one primary role and one public-product visibility sentinel.")
    return tags


def validate_metadata(manifest, projects):
    packages = manifest.get("packages")
    require(type(manifest.get("schemaVersion")) is int and manifest["schemaVersion"] == 1
            and set(manifest) == {"schemaVersion", "packages"}
            and isinstance(packages, dict), "Invalid website manifest.")
    packable = [project for project in projects if project["IsPackable"].lower() == "true"]
    ids = [project["PackageId"] for project in packable]
    require(ids == [ID] and packable[0]["TargetFramework"] == "net8.0", "Unexpected shipping graph.")
    require(packages == {ID: {"visibility": "public-product", "role": "primary"}}, "Unexpected package classification.")
    project = packable[0]
    require(project["RepositoryUrl"] == project["PackageProjectUrl"] == URL, "Repository and project URLs disagree.")
    package_tags(project["PackageTags"])
    return project


def metadata(archive, project, dependencies, commit, symbols):
    package_id = project["PackageId"]
    nuspecs = [name for name in archive.namelist() if name.endswith(".nuspec")]
    require(nuspecs == [f"{package_id}.nuspec"], "Unexpected NuGet manifest.")
    root = ET.fromstring(archive.read(nuspecs[0]))
    top = root.find("{*}metadata")
    require(top is not None, "Missing package metadata.")
    common_fields = {"id": package_id, "version": project["PackageVersion"], "description": project["Description"],
                     "projectUrl": URL}
    if symbols:
        require(top.find("{*}packageTypes/{*}packageType").get("name") == "SymbolsPackage", "Missing symbol package type.")
        require(all(top.find("{*}" + field) is None for field in ("authors", "license", "readme", "icon")),
                "Unexpected library-only fields in the symbol manifest.")
    else:
        common_fields.update(authors="KeelMatrix", readme="README.md", license="MIT", icon=project["PackageIcon"])
        require(top.find("{*}license").get("type") == "expression", "Missing SPDX license expression.")
    for element, expected in common_fields.items():
        require(top.findtext("{*}" + element, default="") == expected, f"Unexpected nuspec {element}.")
    require(package_tags(top.findtext("{*}tags", default="")) == package_tags(project["PackageTags"]),
            "Unexpected NuGet tags.")
    repository = top.find("{*}repository")
    require(repository is not None and repository.get("type") == "git" and repository.get("url") == URL
            and repository.get("commit") == commit, "Unexpected NuGet source revision.")
    groups = top.findall("{*}dependencies/{*}group")
    require(len(groups) == 1 and groups[0].get("targetFramework") == "net8.0", "Unexpected NuGet dependency target.")
    records = groups[0].findall("{*}dependency")
    require(len(records) == len(dependencies) and {item.get("id"): item.get("version") for item in records} == dependencies,
            "Unexpected NuGet dependency versions.")


def inspect_archives(directory, project, dependencies, commit, icon_path, readme_path, repo):
    package_id, version = project["PackageId"], project["PackageVersion"]
    stem = f"{package_id}.{version}"
    expected_files = {f"{stem}.nupkg", f"{stem}.snupkg"}
    require({path.name for path in directory.iterdir()} == expected_files, "Unexpected package artifact set.")
    icon = None
    if project["PackageIcon"]:
        icon = icon_path.read_bytes()
        require(len(icon) <= 200_000 and icon.startswith(b"\x89PNG\r\n\x1a\n") and icon[12:16] == b"IHDR"
                and struct.unpack(">II", icon[16:24]) == (512, 512), "Invalid package icon properties.")
        print(f"icon.png SHA-256 {hashlib.sha256(icon).hexdigest()}")
    for suffix in ("nupkg", "snupkg"):
        path = directory / f"{stem}.{suffix}"
        with ZipFile(path) as archive:
            metadata(archive, project, dependencies, commit, symbols=suffix == "snupkg")
            packaging = {"_rels/.rels", "[Content_Types].xml", f"{package_id}.nuspec"}
            core = [name for name in archive.namelist()
                    if re.fullmatch(r"package/services/metadata/core-properties/[^/]+\.psmdcp", name)]
            require(len(core) == 1, "Unexpected NuGet core properties.")
            if suffix == "nupkg":
                payload = {f"lib/net8.0/{package_id}.dll", f"lib/net8.0/{package_id}.xml", "README.md"} | NOTICES
                if icon is not None:
                    payload.add("icon.png")
                    require(archive.read("icon.png") == icon, "Archive icon does not match the committed source.")
                for name in NOTICES:
                    require(archive.read(name) == (repo / name).read_bytes(), f"Incorrect packed {name}.")
                require(archive.read("README.md") == readme_path.read_bytes(), "Incorrect packed README.")
            else:
                payload = {f"lib/net8.0/{package_id}.pdb"}
                require(archive.read(f"lib/net8.0/{package_id}.pdb").startswith(b"BSJB"), "Expected portable symbols.")
            expected = packaging | payload | set(core)
            require(set(archive.namelist()) == expected and len(archive.namelist()) == len(expected),
                    f"Unexpected {suffix} entries: {archive.namelist()}")
            print(f"{path.name}: {', '.join(sorted(expected))}")
        with path.open("rb") as data:
            print(f"{path.name} SHA-256 {hashlib.file_digest(data, 'sha256').hexdigest()}")


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field.")
    return result


def read_markdown(root, path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{path.relative_to(root).as_posix()}: Expected UTF-8 Markdown.") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("evaluation", type=Path)
    parser.add_argument("--archives", type=Path)
    parser.add_argument("--tag", help="Check the finalized release documents against the evaluated package and exact tag.")
    parser.add_argument("--commit")
    parser.add_argument("--program", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.root / "keelmatrix.website.json").read_text(), object_pairs_hook=unique_fields)
    projects = json.loads(args.evaluation.read_text(encoding="utf-8-sig"))
    shipping = validate_metadata(manifest, projects)
    readme_path = args.root / "src" / shipping["PackageId"] / "README.md"
    root_readme = read_markdown(args.root, args.root / "README.md")
    packed_readme = read_markdown(args.root, readme_path)
    if args.tag:
        changelog = read_markdown(args.root, args.root / "CHANGELOG.md")
        validate_release(args.tag, shipping, changelog, root_readme, packed_readme)
    if args.archives:
        central = ET.parse(args.root / "Directory.Packages.props")
        versions = {package.get("Include"): package.get("Version") for package in central.iter("PackageVersion")}
        dependencies = {name: versions[name] for name in ("PureHDF", "KeelMatrix.Telemetry")}
        inspect_archives(args.archives, shipping, dependencies, args.commit, args.root / "icon.png", readme_path, args.root)
    if args.program:
        root_examples = re.findall(r"(?ms)^```csharp\n(.*?)^```$", root_readme)
        packed_examples = re.findall(r"(?ms)^```csharp\n(.*?)^```$", packed_readme)
        require(root_examples and packed_examples and root_examples[0] == packed_examples[0], "The two quick starts disagree.")
        args.program.write_text(packed_examples[0], encoding="utf-8")


if __name__ == "__main__":
    main()
