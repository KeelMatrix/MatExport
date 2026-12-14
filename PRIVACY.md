# Privacy

The writer uses the destination and its owned sibling temporary file for export. Product-generated exception messages exclude matrix names, values, and paths. OS exceptions and cleanup records can include local details. The library does not log them.

Successful publication is the only operation eligible for telemetry. MatExport uses KeelMatrix.Telemetry to request activation and heartbeat under the tool identifier `matexport`. MatExport supplies no matrix names, dimensions, samples, output paths, or raw errors. Telemetry delivery failures cannot affect the published file or the result of the export.

Shared events use stable pseudonymous project and installation hashes, the event type, and tool, client and schema versions. Activation also includes runtime, operating system, CI status and a timestamp. Heartbeat includes the ISO week. The shared client manages local identity and queue storage and best-effort delivery.

Set `KEELMATRIX_NO_TELEMETRY=1` before starting the process to opt out. See the [shared privacy policy for the minimum supported Telemetry version](https://github.com/KeelMatrix/Telemetry/blob/5b580fcbdb25c900a2d9d1aaee621ef4e89904c1/PRIVACY.md) for configuration precedence, field definitions, and storage details.
