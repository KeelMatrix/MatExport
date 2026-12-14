"""The first-release document checks described in CONTRIBUTING.md."""

from datetime import date
import re
from urllib.parse import urlsplit

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode


MARKDOWN = MarkdownIt("commonmark").enable(["table", "strikethrough"])
NON_MARKDOWN_LINES = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\x85\u2028\u2029\ufeff]")
COMMENT = re.compile(r"<!--[\s\S]*?-->[ \t\n]*")
LABEL = re.compile(r"[A-Za-z0-9_+-]*")
SHELL_FENCES = {"", "sh", "bash", "zsh", "fish", "shell", "console", "shell-session", "powershell", "pwsh", "cmd", "bat"}
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
DOTNET_ORDERS = (("add", "package"), ("package", "add"))
DEVELOPMENT_INSTALL = "Installation (Coming Soon)"

# Recognize the executable and verb before considering any package operands.
# The legacy order accepts one shell word for the project before `package`.
PROJECT_WORD = r'''(?:[^ \t\n"'\\;&|<>]|\\[ \t]|\\[^ \t\n]|"[^"\n]*"|'[^'\n]*')+'''
DOTNET_NAME = r"dotnet(?:\.exe)?"
DOTNET_EXECUTABLE = rf"""(?:{DOTNET_NAME}|"(?:[^"\n]*[/\\])?{DOTNET_NAME}"|'(?:[^'\n]*[/\\])?{DOTNET_NAME}')"""
INSTALL_PREFIX = re.compile(
    rf"(?<![\w.-])(?:(?:&[ \t]*)?{DOTNET_EXECUTABLE}[ \t]+"
    rf"(?:add[ \t]+(?:{PROJECT_WORD}[ \t]+)?package|"
    r"package[ \t]+add)|Install-Package)(?=[ \t]|$)", re.IGNORECASE | re.MULTILINE,
)
PACKAGE_REFERENCE = re.compile(
    r"""<PackageReference(?=[ \t\n])(?:[^"'<>]|"[^"]*"|'[^']*')*?[ \t\n]Include[ \t\n]*=[ \t\n]*["']""",
)
NUGET_PACKAGE_PATH = re.compile(r"/packages/([^/]+)(?:/([^/]+))?/?", re.IGNORECASE)
UNRESERVED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
UNRELEASED = re.compile(
    r"\b(?:unreleased|coming soon|not (?:yet )?(?:been )?(?:released|published)|"
    r"not (?:yet available|available (?:on nuget(?:\.org)?|at this time|yet))|"
    r"(?:release|publication|availability|version) (?:is )?(?:currently )?(?:planned|pending|scheduled)|"
    r"(?:will be|is scheduled to be) (?:available|released|published)|"
    r"(?:available|released|published) (?:soon|later)|in anticipation of the first (?:public )?release)\b",
    re.IGNORECASE,
)
UNFINISHED_NOTE = re.compile(
    r"\b(?:TBD|TODO|now|no longer|previously|formerly|used to|fixed|fixes|corrected|"
    r"resolved|addressed|this removes|changed from)\b", re.IGNORECASE,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def release_markdown(source, path):
    require(not NON_MARKDOWN_LINES.search(source),
            f"{path}: Use LF, CRLF or CR line endings and omit control characters or a byte order mark.")
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    document = SyntaxTreeNode(MARKDOWN.parse(source))
    for block in document.walk():
        if block.type in {"html_block", "html_inline"}:
            # A Markdown HTML block can consume subsequent source through the first
            # closing delimiter. Accept only one complete, standalone comment.
            comment = block.content.strip(" \t\n")
            require(block.type == "html_block" and block.parent is document
                    and COMMENT.fullmatch(comment) and "<!--" not in comment[4:],
                    f"{path}: Use Markdown and complete standalone HTML comments.")
        if block.type == "fence":
            start, end = block.map
            require(block.parent is document and lines[start].startswith(block.markup)
                    and LABEL.fullmatch(block.info.strip(" \t")),
                    f"{path}: Use top-level unindented code fences with an optional single language label.")
            close = rf" {{0,3}}{block.markup[0]}{{{len(block.markup)},}}[ \t]*"
            require(end > start + 1 and re.fullmatch(close, lines[end - 1]),
                    f"{path}: Close each code fence explicitly.")
        require(block.type != "code_block", f"{path}: Use fenced code blocks.")
    return document


def visible_text(inline):
    """Project one Markdown text block, including link labels and image alt text."""
    return "".join(
        " " if part.type in {"softbreak", "hardbreak"} else part.content
        for part in inline.walk()
        if part.type in {"text", "code_inline", "softbreak", "hardbreak"}
    )


def heading(block, tag):
    return block.type == "heading" and block.tag == tag


def release_heading(block):
    return (block.markup == "#" * int(block.tag[1])
            and not any(part.type in {"image", "s"} for part in block.walk()))


def validate_changelog(source, version, finalized):
    path = "CHANGELOG.md"
    document = release_markdown(source, path)
    entries = [block for block in document.walk() if heading(block, "h2")]
    require(len(entries) == 2 and all(block.parent is document and release_heading(block) for block in entries)
            and visible_text(entries[0]) == "[Unreleased]",
            f"{path}: Use one top-level ## [Unreleased] section followed by one release entry.")
    for block in document.walk():
        if block.type == "heading" and block not in entries:
            require(not re.match(rf"\[(?:Unreleased|{VERSION})\]", visible_text(block), re.IGNORECASE),
                    f"{path}: Put release headings at the top level as ## headings.")
    release = entries[1]
    title = visible_text(release)
    if finalized or title != f"[{version}] - Planned":
        dated = re.fullmatch(rf"\[{re.escape(version)}\] - ([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})", title)
        require(dated, f"{path}: Release changelog needs a dated version heading for {version}.")
        try:
            date.fromisoformat(dated[1])
        except ValueError:
            raise ValueError(f"{path}: Release date must be a valid calendar date.") from None

    blocks = [block for block in document.children[document.children.index(release) + 1:]
              if block.type not in {"html_block", "fence"}]
    require(len(blocks) >= 2 and heading(blocks[0], "h3") and release_heading(blocks[0])
            and visible_text(blocks[0]) == "Added"
            and all(block.type == "bullet_list" for block in blocks[1:]),
            f"{path}: The first release needs one ### Added section with visible bullets.")
    for bullets in blocks[1:]:
        for item in bullets.children:
            require(len(item.children) == 1 and item.children[0].type == "paragraph",
                    f"{path}: Use a flat Added list with one paragraph per note.")
            note = " ".join(visible_text(item).split())
            require(re.match(r"[^\W_]", note) and not any(part.type in {"image", "s"} for part in item.walk())
                    and any(part.type == "text" and re.search(r"[^\W\d_]", part.content) for part in item.walk()),
                    f"{path}: Begin each Added note with visible prose.")
            require(not (UNRELEASED.search(note) or UNFINISHED_NOTE.search(note)
                         or re.fullmatch(r"(?:planned|pending)[ .!]*", note, re.IGNORECASE)),
                    f"{path}: Use finalized release notes that describe the initial package.")


def section(document, path, *titles):
    names = {title.casefold() for title in titles}
    headings = [block for block in document.walk()
                if block.type == "heading" and visible_text(block).casefold() in names]
    require(len(headings) == 1 and headings[0].parent is document and heading(headings[0], "h2")
            and release_heading(headings[0]) and visible_text(headings[0]) in titles,
            f"{path}: Use one top-level ## {' or ## '.join(titles)} section.")
    for block in document.children[document.children.index(headings[0]) + 1:]:
        if heading(block, "h1") or heading(block, "h2"):
            break
        yield block


def line_at(block):
    while block.map is None:
        block = block.parent
    return block.map[0] + 1


def url_destination(url, path, block):
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError as error:
        raise ValueError(f"{path}: Invalid URL on line {line_at(block)}.") from error
    if parts.scheme not in {"", "http", "https"} or host is None:
        return "", ""

    def decode_unreserved(escape):
        char = chr(int(escape[0][1:], 16))
        return char if char in UNRESERVED else escape[0]

    return host, re.sub(r"%[0-9A-Fa-f]{2}", decode_unreserved, parts.path)


def check_destinations(document, install_blocks, path, package_id, version, allow_development):
    for block in document.walk():
        if block.type == "image" and not allow_development:
            host, destination = url_destination(block.attrs["src"], path, block)
            require(host != "img.shields.io" or destination.casefold() != "/badge/status-unreleased-yellow",
                    f"{path}: Unreleased status badge on line {line_at(block)}.")
        if block.type != "link":
            continue
        host, destination = url_destination(block.attrs["href"], path, block)
        package = NUGET_PACKAGE_PATH.fullmatch(destination) if host in {"nuget.org", "www.nuget.org"} else None
        if package is None:
            continue
        linked_id, linked_version = package.groups()
        if linked_id.casefold() == package_id.casefold():
            require(linked_version is None or linked_version == version,
                    f"{path}: NuGet link on line {line_at(block)} must pin {package_id} to {version} when versioned.")
        else:
            label = " ".join(visible_text(block).split())
            container = block
            while container.parent is not document:
                container = container.parent
            generic_install_link = container in install_blocks and re.fullmatch(
                r"(?:NuGet(?:\.org)?(?: package)?|package)(?: link)?", label, re.IGNORECASE)
            require(not (generic_install_link or re.search(r"\b(?:MatExport|install)\b", label, re.IGNORECASE)),
                    f"{path}: Install link on line {line_at(block)} must point to {package_id}.")


def validate_readme(source, path, package_id, version, allow_development=False):
    document = release_markdown(source, path)
    titles = ("Install", DEVELOPMENT_INSTALL) if allow_development else ("Install",)
    install_blocks = list(section(document, path, *titles))
    fences = [block for block in install_blocks if block.type == "fence"]
    require(len(fences) == 1 and fences[0].info.strip(" \t").lower() in SHELL_FENCES,
            f"{path}: Install needs one supported shell fence.")
    primary = fences[0]
    # Shell argument boundaries here are ASCII space and tab. Never use split()
    # for the command: NBSP and other Unicode spaces can be literal shell input.
    lines = [line.strip(" \t") for line in primary.content.split("\n") if line.strip(" \t")]
    arguments = tuple(re.split(r"[ \t]+", lines[0])) if len(lines) == 1 else ()
    expected = [("dotnet", *order, package_id, "--version", version) for order in DOTNET_ORDERS]
    require(arguments in expected,
            f"{path}: Install command must name {package_id} and pin version {version} using ASCII shell tokens.")

    examples = [block for block in section(document, path, "Quick Start")
                if block.type == "fence" and block.info.strip(" \t").casefold() in {"csharp", "cs", "c#"}]
    require(len(examples) == 1 and examples[0].info.strip(" \t") == "csharp" and examples[0].content.strip(),
            f"{path}: Quick Start needs one nonempty csharp fence.")

    for block in document.walk():
        if block.type in {"inline", "image", "code_inline"}:
            text = visible_text(block)
        elif block.type == "fence" and block is not primary:
            text = block.content
        else:
            continue
        require(allow_development or not UNRELEASED.search(" ".join(text.split())),
                f"{path}: Release README still marks the package as unreleased.")
        command_text = re.sub(r"[\\`^][ \t]*\n[ \t]*", " ", text)
        require(not (INSTALL_PREFIX.search(command_text) or PACKAGE_REFERENCE.search(text)),
                f"{path}: Use only the install command in the Install fence (see line {line_at(block)}).")
    check_destinations(document, install_blocks, path, package_id, version, allow_development)
    return arguments[1:], examples[0].content


def validate_documents(project, changelog, root_readme, packed_readme, packed_path, tag=None):
    package_id, version = project["PackageId"], project["Version"]
    require(re.fullmatch(VERSION, version) and project["PackageVersion"] == version,
            "PackageVersion and Version disagree or are not a stable version.")
    if tag is not None:
        require(re.fullmatch("v" + VERSION, tag) and tag == f"v{version}", "Release tag and package version disagree.")
    validate_changelog(changelog, version, finalized=tag is not None)
    _, root_example = validate_readme(root_readme, "README.md", package_id, version, allow_development=tag is None)
    arguments, example = validate_readme(packed_readme, packed_path, package_id, version)
    require(root_example == example, f"{packed_path}: Quick Start C# body must match README.md.")
    return arguments, example
