# KeelMatrix.MatExport

![Status: Unreleased](https://img.shields.io/badge/Status-Unreleased-yellow)

Write known-size dense numeric matrices incrementally from .NET to MAT v7.3 files.

Use MatExport when a .NET measurement, acquisition, or simulation program knows its matrix dimensions up front and needs to hand the completed file to MATLAB users. Supply the data as consecutive column blocks as it becomes available.

> [!IMPORTANT]
> This project is currently under active development and has not yet
> been released. The NuGet package is not available at this time.
> Installation instructions are provided in anticipation of the first
> public release.

## Installation (Coming Soon)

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

Each block contains entire columns in column-major order. The first block writes two columns, `[1; 2]` and `[3; 4]`. The second block writes `[5; 6]`. Interleaving blocks for different variables is allowed. Use the `float` overload for `Single` and the `double` overload for `Double`. Keep the buffer unchanged until the append returns.

Use this MATLAB example to load the file and check the expected matrix.

```matlab
s = load("samples.mat");
assert(isequal(s.samples, [1 3 5; 2 4 6]));
```

## Matrices and limits

Declare all dimensions and types before opening the writer. Each matrix has positive 32-bit row and column counts. Names are case-sensitive ASCII, match `[A-Za-z][A-Za-z0-9_]{0,62}`, and must be unique. The 20 MATLAB R2026b keywords are reserved. The 63-character name limit is specific to MatExport.

The defaults and hard ceilings are 64 variables, 8 MiB of numeric data per append, and 64 GiB of total declared numeric data. Construct `MatWriteOptions(maxVariables, maxBlockBytes, maxPayloadBytes)` to lower any of these positive limits. Each complete column must fit in a block. Disk capacity and filesystem limits still apply.

MatExport stores each declared matrix in contiguous, uncompressed HDF5 storage. Working memory scales with one supplied block plus bounded declaration metadata. Independent Python readers check numeric class, orientation, and values, including signed zero, NaN and infinities. Raw HDF5 checks also verify the original numeric words. MATLAB may change NaN payloads during load or arithmetic.

## Completion and errors

`CreateNew` opens an owned sibling temporary file in a trusted local directory. `Complete` publishes it with an atomic, no-overwrite rename on a local filesystem that supports exclusive rename. If that operation is unavailable, `Complete` fails with `IoFailure`. Crash durability, live readers, and network filesystems are outside the supported profile.

Calling `Complete` before all columns are written throws `MatExportException` with `IncompleteFile`. You can write the missing columns and retry. Rejected arguments and cancellation before a write also allow retry. An I/O or finalization failure, or cancellation after mutation and before publication, faults the writer. Dispose it and start a new export.

`DestinationExists` preserves the existing entry, including when a different process creates it during export. After successful completion, further appends or another completion fail with `InvalidState`. The synchronous writer rejects overlapping operations. Cancellation is checked around bounded writes and before publication. A blocking OS operation can run to completion, and cancellation after publication leaves the completed file in place.

Disposing an incomplete or faulted writer closes it and attempts to remove only its own temporary file. Inspect `CleanupFailure` after disposal for a failed cleanup. If `CreateNew` fails after acquiring a temporary file and cleanup also fails, inspect `MatExportException.CleanupFailure`. Keep those details and inner exceptions local because they can include filesystem information.

## Compatibility

The package contains one `net8.0` library. Producer validation used .NET 10.0.16 and .NET 11.0.1 on Windows x64, Linux x64, and Apple silicon (macOS arm64). Windows and Linux ran the full producer corpus. The macOS smoke test used the small corpus and exercised publication from installed packages on both runtimes.

The MAT v7.3 profile covers known-size, dense, two-dimensional `single` and `double` matrices. MATLAB R2026b Update 3 on Windows x64 passed reader qualification for this profile. The tests used `whos -file` and `load` to check metadata and values, and `matfile` to check selected columns from a double matrix in a file larger than 2 GiB.

The .NET producer uses managed HDF5. Install MATLAB separately on the reader. Publication requires a trusted local directory on a filesystem that supports atomic, no-overwrite rename. See [Completion and errors](#completion-and-errors).

Cells, structs, complex or sparse values, strings, empty matrices, compression, arbitrary slices, existing-file editing, caller-owned streams, and a CLI are outside its scope.

## Telemetry

After successful publication, MatExport requests best-effort usage telemetry. Delivery failures cannot affect the export. Set `KEELMATRIX_NO_TELEMETRY=1` before starting the process to opt out. See the [MatExport privacy policy](PRIVACY.md) for data, storage, and opt-out details.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for validation and [SECURITY.md](SECURITY.md) for private vulnerability reporting.
