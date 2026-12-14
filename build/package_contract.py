"""Validate package metadata, release state, and the produced NuGet archives."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ID = "KeelMatrix.MatExport"
URL = "https://github.com/KeelMatrix/MatExport"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
NOTICES = {"LICENSE", "PRIVACY.md", "SECURITY.md", "THIRD-PARTY-NOTICES.md"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_metadata(manifest, projects):
    packages = manifest.get("packages")
    require(manifest.get("schemaVersion") == 1 and set(manifest) == {"schemaVersion", "packages"}
            and isinstance(packages, dict), "Invalid website manifest.")
    packable = [project for project in projects if project["IsPackable"].lower() == "true"]
    ids = [project["PackageId"] for project in packable]
    require(set(packages) == set(ids) and len(ids) == len(set(ids)), "Manifest and packable projects disagree.")
    primary = []
    for project in packable:
        package_id = project["PackageId"]
        classification = packages[package_id]
        tags = re.split(r"[;\s]+", project["PackageTags"].strip())
        require(set(classification) == {"visibility", "role"}, "Unexpected package classification fields.")
        visibility, role = classification["visibility"], classification["role"]
        require(visibility == "public-product" and role in {"primary", "secondary"}, "Unexpected package classification.")
        require(project["RepositoryUrl"] == project["PackageProjectUrl"] == URL, "Repository and project URLs disagree.")
        require(tags.count("keelmatrix-public-product") == 1 and "keelmatrix-internal-package" not in tags,
                "Package visibility sentinels disagree.")
        require(tags.count("keelmatrix-primary") == (role == "primary"), "Package role sentinels disagree.")
        if role == "primary":
            primary.append(package_id)
    require(primary == [ID], "Expected exactly one primary MatExport package.")
    require(ids == [ID] and packable[0]["TargetFramework"] == "net8.0", "Unexpected shipping graph.")
    return packable[0]


def validate_release(tag, version, changelog, root_readme, packed_readme):
    require(re.fullmatch("v" + VERSION, tag) and tag == f"v{version}", "Release tag and package version disagree.")
    heading = re.search(r"^## \[([^]]+)\] — ([^\n]+)$", changelog, re.MULTILINE)
    require(heading and heading[1] == version, "First changelog entry must match the release version.")
    date = heading[2]
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date), "Release changelog needs a date.")
    datetime.date.fromisoformat(date)
    require(re.search(r"(?im)^## .*?\b(planned|unreleased|tbd)\b", changelog) is None,
            "Release changelog has an unfinished heading.")
    require(re.search(r"(?im)^\s*(?:[-*]\s+)?(?:TBD|TODO|not yet published)\b", changelog) is None,
            "Release changelog has unfinished content.")
    for readme in (root_readme, packed_readme):
        require(not re.search(r"(?i)status[-: ]+unreleased|installation \(coming soon\)|not yet\s+been released", readme),
                "Release README still marks the package as unreleased.")
        require(re.search(r"(?m)^## Install\s*$", readme), "Release README is missing its install heading.")
        require(f"dotnet add package {ID} --version {version}" in readme, "README install version does not match.")


def metadata(archive, project, dependencies, commit, symbols):
    nuspecs = [name for name in archive.namelist() if name.endswith(".nuspec")]
    require(nuspecs == [f"{ID}.nuspec"], "Unexpected NuGet manifest.")
    root = ET.fromstring(archive.read(nuspecs[0]))
    top = root.find("{*}metadata")
    require(top is not None, "Missing package metadata.")
    common_fields = {"id": ID, "version": project["PackageVersion"], "description": project["Description"],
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
    require(re.split(r"[;\s]+", top.findtext("{*}tags", default="").strip())
            == re.split(r"[;\s]+", project["PackageTags"].strip()), "Unexpected NuGet tags.")
    repository = top.find("{*}repository")
    require(repository is not None and repository.get("type") == "git" and repository.get("url") == URL
            and repository.get("commit") == commit, "Unexpected NuGet source revision.")
    groups = top.findall("{*}dependencies/{*}group")
    require(len(groups) == 1 and groups[0].get("targetFramework") == "net8.0", "Unexpected NuGet dependency target.")
    records = groups[0].findall("{*}dependency")
    require(len(records) == len(dependencies) and {item.get("id"): item.get("version") for item in records} == dependencies,
            "Unexpected NuGet dependency versions.")


def inspect_archives(directory, project, dependencies, commit, icon_path, readme_path, repo):
    version = project["PackageVersion"]
    stem = f"{ID}.{version}"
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
            packaging = {"_rels/.rels", "[Content_Types].xml", f"{ID}.nuspec"}
            core = [name for name in archive.namelist()
                    if re.fullmatch(r"package/services/metadata/core-properties/[^/]+\.psmdcp", name)]
            require(len(core) == 1, "Unexpected NuGet core properties.")
            if suffix == "nupkg":
                payload = {f"lib/net8.0/{ID}.dll", f"lib/net8.0/{ID}.xml", "README.md"} | NOTICES
                if icon is not None:
                    payload.add("icon.png")
                    require(archive.read("icon.png") == icon, "Archive icon does not match the committed source.")
                for name in NOTICES:
                    require(archive.read(name) == (repo / name).read_bytes(), f"Incorrect packed {name}.")
                require(archive.read("README.md") == readme_path.read_bytes(), "Incorrect packed README.")
            else:
                payload = {f"lib/net8.0/{ID}.pdb"}
                require(archive.read(f"lib/net8.0/{ID}.pdb").startswith(b"BSJB"), "Expected portable symbols.")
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("evaluation", type=Path)
    parser.add_argument("--archives", type=Path)
    parser.add_argument("--tag")
    parser.add_argument("--commit")
    parser.add_argument("--program", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.root / "keelmatrix.website.json").read_text(), object_pairs_hook=unique_fields)
    projects = json.loads(args.evaluation.read_text(encoding="utf-8-sig"))
    shipping = validate_metadata(manifest, projects)
    readme_path = args.root / "src" / ID / "README.md"
    root_readme = (args.root / "README.md").read_text(encoding="utf-8")
    packed_readme = readme_path.read_text(encoding="utf-8")
    if args.tag:
        validate_release(args.tag, shipping["PackageVersion"], (args.root / "CHANGELOG.md").read_text(encoding="utf-8"),
                         root_readme, packed_readme)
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
