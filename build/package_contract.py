"""Validate package metadata, release state, and the produced NuGet archives."""
import argparse
from dataclasses import dataclass
import datetime
import hashlib
from html import unescape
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
HEADING = re.compile(r"##[ \t]+(.+)")
FENCE_OPEN = re.compile(r'( {0,3})(`{3,}|~{3,})(.*)')
RAW_HTML = re.compile(r"<!--|-->|<![A-Za-z\[]|<\?|</?[A-Za-z][\w:-]*(?:[ \t/>]|$)")
SHELL_FENCES = {"", "sh", "bash", "zsh", "fish", "shell", "console", "shell-session", "powershell", "pwsh", "cmd", "bat"}
INSTALL_COMMAND = re.compile(r"\bdotnet\s+(?:add\s+package|package\s+add)\b", re.IGNORECASE)
UNAVAILABLE = (r"\b(?:not (?:yet )?(?:been )?(?:released|published)|not yet available|"
               r"not available (?:on nuget(?:\.org)?|at this time))\b")
BULLET = re.compile(r"[-*+][ \t]+[^\W_]")


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class CodeFence:
    language: str
    lines: tuple[str, ...]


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


def sections(markdown, path):
    """Read the top-level headings, text and code fences used by release documents."""
    body = []
    result = [(None, body)]
    lines = iter(markdown.splitlines())
    for line in lines:
        if line.startswith("<!--"):
            line = line[4:]
            while "-->" not in line:
                line = next(lines, None)
                require(line is not None, f"{path}: Unclosed HTML comment.")
            require(not line.split("-->", 1)[1].strip(), f"{path}: Put HTML comments on separate lines.")
            body.append("")
            continue

        fence = FENCE_OPEN.fullmatch(line)
        if fence:
            indent, marker, info = fence.groups()
            require(not indent and re.fullmatch(r"[\w+-]*", info.strip()),
                    f"{path}: Use an unindented fence with a single language label.")
            close = re.compile(rf"{marker[0]}{{{len(marker)},}}[ \t]*")
            code = []
            for code_line in lines:
                if close.fullmatch(code_line):
                    break
                code.append(code_line)
            else:
                raise ValueError(f"{path}: Unclosed code fence.")
            body.append(CodeFence(info.strip().lower(), tuple(code)))
            continue

        require(not RAW_HTML.search(line), f"{path}: Use Markdown text and standalone HTML comments.")
        require(not re.fullmatch(r" {0,3}(?:=+|-+)[ \t]*", line),
                f"{path}: Use # headings in release documents.")
        heading = HEADING.fullmatch(line.strip(" \t"))
        if heading:
            title = re.sub(r"[ \t]+#+$", "", heading[1].rstrip()).strip()
            require(line.startswith("##"), f"{path}: Use unindented section headings.")
            body = []
            result.append((title, body))
        else:
            body.append(line)
    return result


def prose(markdown):
    # Release wording can span lines and use inline emphasis or quote markers.
    text = re.sub(r"(?m)^[ \t]*(?:>[ \t]*)+", "", markdown)
    text = re.sub(r"\\[ \t]*\n", "\n", text)
    return " ".join(re.sub(r"[*_`]", "", unescape(text)).split())


def validate_release_readme(readme, path, package_id, version):
    document = sections(readme, path)
    displayed_text = prose("\n".join(
        line for title, body in document for line in (title or "", *body) if isinstance(line, str)
    ))
    require(not re.search(r"status[-: ]+unreleased|installation \(coming soon\)|" + UNAVAILABLE,
                          displayed_text, re.IGNORECASE),
            f"{path}: Release README still marks the package as unreleased.")

    install = [body for title, body in document if title == "Install"]
    require(len(install) == 1, f"{path}: Release README needs one Install section.")
    fences = [block for block in install[0] if isinstance(block, CodeFence)]
    require(len(fences) == 1 and fences[0].language in SHELL_FENCES,
            f"{path}: Install needs one supported shell fence.")
    commands = [" ".join(line.split()) for line in fences[0].lines if line.strip()]
    expected = [f"dotnet {order} {package_id} --version {version}" for order in ("add package", "package add")]
    require(len(commands) == 1 and commands[0] in expected,
            f"{path}: Install command must name {package_id} and pin version {version}.")
    require(not INSTALL_COMMAND.search(displayed_text), f"{path}: Put the install command in the Install fence.")
    for _, body in document:
        for block in body:
            if isinstance(block, CodeFence) and block is not fences[0]:
                require(block.language not in SHELL_FENCES and not INSTALL_COMMAND.search(" ".join(block.lines)),
                        f"{path}: Put the install command in the Install fence.")


def validate_release(tag, project, changelog, root_readme, packed_readme):
    package_id, version = project["PackageId"], project["Version"]
    require(re.fullmatch("v" + VERSION, tag) and tag == f"v{version}", "Release tag and package version disagree.")
    require(project["PackageVersion"] == version, "PackageVersion and Version disagree.")
    entries = sections(changelog, "CHANGELOG.md")[1:]
    require(len(entries) == 2 and entries[0][0] == "[Unreleased]",
            "CHANGELOG.md: Use one [Unreleased] section followed by one release entry.")
    heading, blocks = entries[1]
    dated = re.fullmatch(rf"\[{re.escape(version)}\] - ([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})", heading)
    require(dated, "CHANGELOG.md: Release changelog needs a dated version heading.")
    try:
        datetime.date.fromisoformat(dated[1])
    except ValueError:
        raise ValueError("CHANGELOG.md: Release date must be a valid calendar date.") from None

    body = "\n".join(line for line in blocks if isinstance(line, str))
    notes = [line.rstrip() for line in body.splitlines() if line.strip()]
    require(len(notes) >= 2 and notes[0] == "### Added" and BULLET.match(notes[1]),
            "CHANGELOG.md: The first release needs one Added section with visible bullets.")
    require(all(BULLET.match(line) or re.match(r" {2}[^\W_]", line) for line in notes[2:]),
            "CHANGELOG.md: Use a flat Added list with plain text at the start of each note.")
    unfinished = re.search(r"\b(?:TBD|TODO|unreleased|coming soon|not yet (?:been )?(?:published|released|available)|"
                           r"(?:release|publication|version) (?:is )?(?:currently )?(?:planned|pending)|"
                           r"(?:published|released) (?:later|soon)|now|no longer|previously|formerly|used to|"
                           r"fixed|fixes|corrected|resolved|addressed|this removes|changed from)\b",
                           prose(body), re.IGNORECASE)
    placeholder = re.search(r"(?im)^[-*+][ \t]+(?:planned|pending)[ \t.!]*$", body)
    require(not unfinished and not placeholder,
            "CHANGELOG.md: Use finalized release notes that describe the initial package.")
    validate_release_readme(root_readme, "README.md", package_id, version)
    validate_release_readme(packed_readme, f"src/{package_id}/README.md", package_id, version)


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
    readme_path = args.root / "src" / shipping["PackageId"] / "README.md"
    root_readme = (args.root / "README.md").read_text(encoding="utf-8")
    packed_readme = readme_path.read_text(encoding="utf-8")
    if args.tag:
        validate_release(args.tag, shipping, (args.root / "CHANGELOG.md").read_text(encoding="utf-8"),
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
