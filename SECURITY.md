# Security Policy

## Reporting a Vulnerability

Report vulnerabilities privately to keelmatrix@gmail.com or through a [private GitHub security advisory](https://github.com/KeelMatrix/MatExport/security/advisories/new). Include the affected version, runtime, operating system, impact, and a minimal synthetic reproduction. Keep vulnerabilities out of public issues and keep confidential data out of reports.

## Supported Versions

Security fixes target the latest maintained release line.

## File ownership

Give the writer a trusted local directory. An actor who controls the parent directory can interfere with the export. The writer owns a newly created sibling temporary file until it publishes a complete file. It inherits application and filesystem permissions. Restrict access to the directory if the matrix is sensitive.

The library never replaces an existing destination. A failed cleanup can leave the temporary file in the directory. Its path and exception are available to the caller through `CleanupFailure`. Treat inner exceptions and cleanup details as local diagnostic information.

See [PRIVACY.md](https://github.com/KeelMatrix/MatExport/blob/main/PRIVACY.md) for telemetry behavior and opt-out.
