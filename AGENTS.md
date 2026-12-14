# Working on MatExport

The writer lives in `src/KeelMatrix.MatExport`. Its tests and synthetic interoperability corpus live in `tests/`. Read the affected writer code, API baseline, and tests before editing. Keep changes focused on the behavior under test.

Set `KEELMATRIX_NO_TELEMETRY=1` before any build or test. Start with a filtered Release test. Run `pwsh ./build/Validate.ps1` for a complete local validation and report the commands and results. See [CONTRIBUTING.md](CONTRIBUTING.md) for the package and reader checks.
