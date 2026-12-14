# Contributing

Use the .NET SDK selected by `global.json`, the .NET 10 and 11 runtimes, PowerShell 7, and Python 3.13 with the test dependencies in `build/requirements.txt`. Set `KEELMATRIX_NO_TELEMETRY=1` before building, testing, or running a sample. Use synthetic matrices in issues and tests. See [SECURITY.md](SECURITY.md) for vulnerabilities.

```powershell
$env:KEELMATRIX_NO_TELEMETRY = '1'
python -m pip install --require-hashes --only-binary=:all: -r build/requirements.txt
./build/Validate.ps1
```

Validation uses the repository lock files, verifies formatting, builds and runs the Release tests, and checks the generated package with isolated .NET 10 and 11 consumers. The installed tests verify the README example, exclusive publication, and process telemetry opt-out. Archives and the corpus are in `artifacts/validation`. Windows and Linux validation use the full corpus, which needs about 2.2 GiB of free disk space. The macOS arm64 job uses the small corpus.

Keep local feeds in `local-feed/` and coverage reports in `coverage/`. Git ignores those directories, package archives, and local `.env`, `.env.*`, and `keelmatrix.telemetry.json` files. Commit the shared `NuGet.config` and project lock files when deliberately changing the restore configuration.

The standard pack requires the committed repository-root `icon.png`. The `-AllowMissingIcon` option enables a local diagnostic pack and quick start when the icon is absent. That archive is unsuitable for publication. The release workflow requires the icon and checks the exact package and symbols.

## First-release documents

The release workflow calls `./build/Validate.ps1 -ReleaseTag <tag>` before building or packing. The tag must be `v` followed by the evaluated project `Version`, and `PackageVersion` must agree. Keep the pre-release wording during development.

- Finalize `CHANGELOG.md` with `## [Unreleased]` followed by `## [<version>] - YYYY-MM-DD`. In the dated entry, put a flat list of consumer-facing changes under `### Added`. Begin each bullet with plain text. A wrapped bullet may continue on a line indented by two spaces. Comments and fenced examples do not count as release notes.
- In both `README.md` and `src/KeelMatrix.MatExport/README.md`, remove obsolete availability text and use one `## Install` section with a single shell fence. Put exactly one command in the fence, either `dotnet add package <PackageId> --version <Version>` or `dotnet package add <PackageId> --version <Version>`. Use the evaluated project values. Use the example's own language label for code outside `Install`.
- Use unindented section headings and fences. Use backticks or tildes for fences. Supported shell labels are `sh`, `bash`, `zsh`, `fish`, `shell`, `console`, `shell-session`, `powershell`, `pwsh`, `cmd`, and `bat`. An unlabeled fence also works for the install command. Place HTML comments on separate lines. Use Markdown for the visible release text.

Review the rendered READMEs and the dated release notes for accuracy and clarity before tagging.

## MATLAB reader qualification

Copy the generated `types.mat`, `over2gib.mat` and package consumer `samples.mat` to the same directory on a licensed Windows x64 MATLAB R2026b host. Run the following from the repository root, substituting the full corpus path.

```powershell
matlab -batch "addpath('tests/interop'); verifyMatlab('C:/path/to/corpus')"
```

Capture the release, architecture, and checks printed by the script. The independent Python reader is used during producer validation. MATLAB qualification runs separately.

For public API changes, update the API baseline using the PublicApiAnalyzers code fix and keep both READMEs and XML comments aligned with the tests.
