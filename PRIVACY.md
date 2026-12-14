# Privacy

The writer uses the destination and its owned sibling temporary file for export. Product-generated exception messages exclude matrix names, values, and paths. OS exceptions and cleanup records can include local details. The library does not log them.

Successful publication is the only operation eligible for telemetry. MatExport uses KeelMatrix.Telemetry 0.1.1 to request activation and heartbeat under the tool identifier `matexport`. It does not provide names, dimensions, samples, output paths, or raw errors. The shared package handles best-effort outbound delivery, anonymous project identity, and local storage for identity and queued events.

Set `KEELMATRIX_NO_TELEMETRY=1` before starting the process to opt out. See the [shared telemetry privacy policy](https://github.com/KeelMatrix/Telemetry/blob/5b580fcbdb25c900a2d9d1aaee621ef4e89904c1/PRIVACY.md) for opt-out precedence, payloads, and storage.
