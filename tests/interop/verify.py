"""Check the synthetic MAT corpus with independent HDF5 and MAT readers."""
import argparse
from pathlib import Path

import h5py
import hdf5storage
import numpy as np


def verify_layout(path, declarations):
    with path.open("rb") as stream:
        header = stream.read(520)
    assert header.startswith(b"MATLAB 7.3 MAT-file")
    assert header[116:128] == b"\x00" * 9 + b"\x02IM"
    assert header[128:512] == b"\x00" * 384
    assert header[512:520] == b"\x89HDF\r\n\x1a\n"
    with h5py.File(path, "r") as mat:
        assert mat.userblock_size == 512
        assert set(mat) == set(declarations)
        for name, (rows, columns, numeric_type, dtype) in declarations.items():
            data = mat[name]
            assert data.shape == (columns, rows)
            assert data.dtype == np.dtype(dtype)
            assert data.attrs["MATLAB_class"] == numeric_type
            assert data.attrs.get_id("MATLAB_class").shape == ()
            assert data.attrs.get_id("MATLAB_class").dtype == np.dtype("S6")
            assert data.id.get_create_plist().get_layout() == h5py.h5d.CONTIGUOUS
            assert data.id.get_create_plist().get_nfilters() == 0
    print(f"{path.name}: valid MAT header and contiguous unfiltered HDF5 layout.")


def verify_types(root):
    path = root / "types.mat"
    declarations = {"measurements": (3, 5, b"double", "<f8"), "Measurements": (3, 5, b"single", "<f4")}
    verify_layout(path, declarations)
    doubles = np.array(
        [1, -2, 3, -0.0, 0, np.inf, -np.inf, 0, np.nextafter(0., 1.), 9.5, 10.25, -11.5, -12.25,
         np.finfo(np.float64).max, 14.5], dtype="<f8")
    singles = np.array(
        [101, -102, 103, -0.0, 0, np.inf, -np.inf, 0, np.nextafter(np.float32(0.), np.float32(1.)),
         109.5, 110.25, -111.5, -112.25, np.finfo(np.float32).max, 114.5], dtype="<f4")
    doubles.view("<u8")[7] = 0x7FF8000000001234
    singles.view("<u4")[7] = 0x7FC01234
    readback = hdf5storage.loadmat(path)
    assert set(readback) == set(declarations)
    with h5py.File(path, "r") as raw:
        for name, words, unsigned in (("measurements", doubles, "<u8"), ("Measurements", singles, "<u4")):
            assert readback[name].shape == (3, 5)
            assert readback[name].dtype == words.dtype
            np.testing.assert_array_equal(readback[name].ravel(order="F").view(unsigned), words.view(unsigned))
            np.testing.assert_array_equal(raw[name][:].ravel().view(unsigned), words.view(unsigned))
    print("types.mat: exact class, shape and all 30 numeric words match in both readers.")


def verify_large(root, filename, blocks, full_read):
    path = root / filename
    rows, columns_per_block = 16, 8192
    columns = columns_per_block * blocks
    verify_layout(path, {"large": (rows, columns, b"double", "<f8")})
    with h5py.File(path, "r") as mat:
        dataset = mat["large"]
        if full_read:
            for first in range(0, columns, columns_per_block):
                actual = dataset[first:first + columns_per_block, :].ravel()
                expected = np.arange(first * rows, (first + columns_per_block) * rows, dtype=np.float64) + 0.25
                np.testing.assert_array_equal(actual, expected)
            print(f"{filename}: all {columns * rows:,} values match.")
        else:
            assert path.stat().st_size > 2**31
            boundary = (2**31) // (rows * 8)
            for column in (0, 8191, 8192, boundary - 1, boundary, boundary + 1, columns - 1):
                np.testing.assert_array_equal(dataset[column, :], np.arange(column * rows, (column + 1) * rows) + 0.25)
            print(f"{filename}: selected columns match across the block and 2 GiB boundaries.")


def verify_quickstart(root):
    path = root / "samples.mat"
    verify_layout(path, {"samples": (2, 3, b"double", "<f8")})
    np.testing.assert_array_equal(hdf5storage.loadmat(path)["samples"], [[1, 3, 5], [2, 4, 6]])
    print("samples.mat: package consumer produced the documented matrix.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("scope", choices=("small", "full", "quickstart"))
    args = parser.parse_args()
    print(f"hdf5storage {hdf5storage.__version__}, h5py {h5py.__version__}, NumPy {np.__version__}.")
    if args.scope == "quickstart":
        verify_quickstart(args.directory)
        return
    verify_types(args.directory)
    if args.scope == "full":
        verify_large(args.directory, "64mib.mat", 64, full_read=True)
        verify_large(args.directory, "over2gib.mat", 2049, full_read=False)


if __name__ == "__main__":
    main()
