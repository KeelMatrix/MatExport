# Contributing

Use the .NET SDK selected by `global.json`, the .NET 10 and 11 runtimes, PowerShell 7, and Python 3.13 with the test dependencies in `build/requirements.txt`. Set `KEELMATRIX_NO_TELEMETRY=1` before building, testing, or running a sample. Use synthetic matrices in issues and tests. See [SECURITY.md](SECURITY.md) for vulnerabilities.

```powershell
$env:KEELMATRIX_NO_TELEMETRY = '1'
python -m pip install --require-hashes --only-binary=:all: -r build/requirements.txt
./build/Validate.ps1
```

Validation uses the repository lock files, verifies formatting, builds and runs the Release tests, and checks the generated package with isolated .NET 10 and 11 consumers. Each consumer uses the pack README's validated install arguments and C# example. Validation compares the archive README to the preflight input, restores from the mapped local feed, and checks the restored package hash, matrix output, exclusive publication, and process telemetry opt-out. Archives and the corpus are in `artifacts/validation`. Windows and Linux validation use the full corpus, which needs about 2.2 GiB of free disk space. The macOS arm64 job uses the small corpus.

Keep local feeds in `local-feed/` and coverage reports in `coverage/`. Git ignores those directories, package archives, and local `.env`, `.env.*`, and `keelmatrix.telemetry.json` files. Commit the shared `NuGet.config` and project lock files when deliberately changing the restore configuration.

The standard pack requires the committed repository-root `icon.png`. The `-AllowMissingIcon` option enables a local diagnostic pack and quick start when the icon is absent. That archive is unsuitable for publication. The release workflow requires the icon and checks the exact package and symbols.

## First-release documents

Both workflows call `./build/Validate.ps1`, which validates the README examples before restore, build, tests, and pack. The shipping project and shared build props provide the evaluated Release package ID and version. `Version` and `PackageVersion` must agree. The release workflow requires `-ReleaseTag <tag>` with `v` followed by that version. Keep the root development markers and the planned changelog entry until release finalization. The shared document check lives in [build/release_documents.py](build/release_documents.py).

- Save the documents as UTF-8 with LF, CRLF, or CR line endings. The check uses CommonMark structure, including Markdown links, image alt text, and GFM tables and strikethrough. Use Markdown for content and keep HTML comments complete and on their own lines at the top level. Use top-level, unindented fences with an explicit closing fence and at most one language label.
- Finalize `CHANGELOG.md` with top-level `## [Unreleased]` and `## [<version>] - YYYY-MM-DD` headings in that order. Use a valid calendar date. Put a flat list under `### Added` in the dated entry. Each bullet should be one visible paragraph describing the initial package, with no placeholders or pre-release remediation history. Emphasis, link labels, and ordinary wrapped lines are supported. Comments and fenced examples can accompany the list but only its visible bullets satisfy the release note requirement.
- Give each README one top-level `## Install` section with one shell fence. During development the root README uses `## Installation (Coming Soon)`. Put one copy-ready line in each fence, either `dotnet add package <PackageId> --version <Version>` or `dotnet package add <PackageId> --version <Version>`. Separate unquoted arguments with ASCII spaces or tabs. The second command order requires the .NET 10 SDK or later. The fence can be unlabeled or use `sh`, `bash`, `zsh`, `fish`, `shell`, `console`, `shell-session`, `powershell`, `pwsh`, `cmd`, or `bat`.
- Keep the install command in that fence. Additional .NET package-add examples, Package Manager Console `Install-Package`, and XML `PackageReference` instructions fail the check in rendered prose, inline code, and fenced examples. This includes conventional quoted executable or project paths, the PowerShell call operator, and line continuations. Use the evaluated version in versioned MatExport NuGet links.
- Put one nonempty `csharp` fence in each top-level `## Quick Start` section. The two bodies must match after line-ending normalization. Backtick and tilde fences of three or more characters are supported. The package input is the README beside the shipping project, packed as `README.md` at the archive root.
- At release finalization, remove availability markers from both READMEs. The check reads wrapped prose, emphasis, link labels, badge alt text, and the resolved image destination for the Unreleased Shields badge.

Review the exact candidate's rendered READMEs and dated release notes for editorial accuracy before tagging. The automated check covers the document forms above.

## MATLAB reader qualification

Copy the generated `types.mat`, `over2gib.mat` and package consumer `samples.mat` to the same directory on a licensed Windows x64 MATLAB R2026b host. Run the following from the repository root, substituting the full corpus path.

```powershell
matlab -batch "addpath('tests/interop'); verifyMatlab('C:/path/to/corpus')"
```

Capture the release, architecture, and checks printed by the script. The independent Python reader is used during producer validation. MATLAB qualification runs separately.

For public API changes, update the API baseline using the PublicApiAnalyzers code fix and keep both READMEs and XML comments aligned with the tests.
