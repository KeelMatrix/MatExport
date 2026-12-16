# KeelMatrix.MatExport

Write known-size dense numeric matrices incrementally from .NET to MAT v7.3 files.

## Install

Run this command from your .NET project directory.

```sh
dotnet add package KeelMatrix.MatExport --version 0.1.0
```

## Quick Start

```csharp
using KeelMatrix.MatExport;

using var writer = MatFileWriter.CreateNew("samples.mat", new[]
{
    new MatMatrixDefinition("samples", 2, 3, MatNumericType.Double)
});
writer.AppendColumns("samples", new double[] { 1, 2, 3, 4 }, 2);
writer.AppendColumns("samples", new double[] { 5, 6 }, 1);
writer.Complete();
```

Each block contains consecutive complete columns in column-major order. Use `float` values for `Single` and `double` values for `Double`. Keep the buffer unchanged until the append returns.

## Usage and compatibility

Declare the dimensions and type of each dense, two-dimensional `single` or `double` matrix before opening the writer. Choose a new file in a trusted local directory on a filesystem with exclusive rename support. `Complete` publishes only after every column has been written and preserves an existing destination. Dispose an incomplete or failed writer to attempt cleanup of its temporary file.

The library targets `net8.0`. Producer validation used .NET 10 and .NET 11 on Windows x64, Linux x64, and Apple silicon. MATLAB R2026b Update 3 on Windows x64 passed reader qualification for this MAT v7.3 profile. Install MATLAB separately on the reader. See the [MatExport compatibility guide](https://github.com/KeelMatrix/MatExport/blob/main/README.md#compatibility) for the test scope and limits.

## Telemetry

After successful publication, MatExport requests best-effort usage telemetry. Delivery failures cannot affect the export. Set `KEELMATRIX_NO_TELEMETRY=1` before starting the process to opt out. See the [MatExport privacy policy](https://github.com/KeelMatrix/MatExport/blob/main/PRIVACY.md).

See the [security policy](https://github.com/KeelMatrix/MatExport/blob/main/SECURITY.md) for private vulnerability reporting.
