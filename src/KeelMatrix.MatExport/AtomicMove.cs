using System.ComponentModel;
using System.Runtime.InteropServices;

namespace KeelMatrix.MatExport;

internal static partial class AtomicMove
{
    private const int AtCurrentDirectory = -100;
    private const uint RenameNoReplace = 1;
    private const uint RenameExclusive = 4;
    private const int LinuxX64RenameAt2 = 316;

    // File.Move can use a separate existence check followed by an overwriting
    // rename on Unix. Ask the filesystem to check and rename in one operation.
    internal static void Publish(string source, string destination)
    {
        bool succeeded;
        bool windows = OperatingSystem.IsWindows();
        try
        {
            if (windows)
            {
                succeeded = MoveFileEx(WindowsPath(source), WindowsPath(destination), flags: 0);
            }
            else if (OperatingSystem.IsLinux())
            {
                // The Linux x64 kernel ABI is shared by glibc and musl. Musl
                // exposes syscall(), but does not export a renameat2 wrapper.
                succeeded = RuntimeInformation.ProcessArchitecture == Architecture.X64
                    ? SyscallRenameAt2(LinuxX64RenameAt2, AtCurrentDirectory, source, AtCurrentDirectory, destination, RenameNoReplace) == 0
                    : RenameAt2(AtCurrentDirectory, source, AtCurrentDirectory, destination, RenameNoReplace) == 0;
            }
            else if (OperatingSystem.IsMacOS())
            {
                succeeded = RenameExclusiveMac(source, destination, RenameExclusive) == 0;
            }
            else
            {
                throw new IOException("Atomic file publication is unavailable on this platform.");
            }
        }
        catch (EntryPointNotFoundException exception)
        {
            throw new IOException("The operating system does not provide an exclusive rename operation.", exception);
        }

        if (succeeded)
        {
            return;
        }

        int error = Marshal.GetLastPInvokeError();
        var cause = new Win32Exception(error);
        if (windows ? error is 80 or 183 : error == 17)
        {
            throw new MatExportException(MatExportErrorCode.DestinationExists, "The destination already exists.", cause);
        }

        throw new IOException("The filesystem did not publish the temporary file.", cause);
    }

    private static string WindowsPath(string path)
    {
        // Match the path prefix rules used by .NET's Windows filesystem calls.
        if (path.Length < 260 && !path.EndsWith('.') && !path.EndsWith(' ')
            || path.StartsWith(@"\\?\", StringComparison.Ordinal)
            || path.StartsWith(@"\??\", StringComparison.Ordinal)
            || path.StartsWith(@"\\.\", StringComparison.Ordinal))
        {
            return path;
        }
        if (path.StartsWith(@"\\", StringComparison.Ordinal))
        {
            return @"\\?\UNC\" + path[2..];
        }

        return @"\\?\" + path;
    }

    [LibraryImport("kernel32.dll", EntryPoint = "MoveFileExW", SetLastError = true, StringMarshalling = StringMarshalling.Utf16)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool MoveFileEx(string source, string destination, uint flags);

    [LibraryImport("libc", EntryPoint = "renameat2", SetLastError = true, StringMarshalling = StringMarshalling.Utf8)]
    private static partial int RenameAt2(int sourceDirectory, string source, int destinationDirectory, string destination, uint flags);

    [LibraryImport("libc", EntryPoint = "syscall", SetLastError = true, StringMarshalling = StringMarshalling.Utf8)]
    private static partial nint SyscallRenameAt2(nint number, nint sourceDirectory, string source, nint destinationDirectory, string destination, nuint flags);

    [LibraryImport("libSystem.B.dylib", EntryPoint = "renamex_np", SetLastError = true, StringMarshalling = StringMarshalling.Utf8)]
    private static partial int RenameExclusiveMac(string source, string destination, uint flags);
}
