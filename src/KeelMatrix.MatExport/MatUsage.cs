using KeelMatrix.Telemetry;

namespace KeelMatrix.MatExport;

internal static class MatUsage
{
    private static readonly Lazy<Client> Client = new(() => new Client("matexport", typeof(MatFileWriter)));

    internal static void TrackPublication()
    {
        Client.Value.TrackActivation();
        Client.Value.TrackHeartbeat();
    }
}
