// A01:2025 Broken Access Control — SSRF defense (SSRF was A10:2021, absorbed
// into A01 in 2025 as a server-side access control failure over egress).
//
// Threat: an endpoint accepts a URL (webhook target, image fetcher, importer)
// and the server fetches it. Attackers pivot to internal services:
// http://169.254.169.254/ (cloud metadata), http://localhost:2375/ (Docker),
// internal admin panels, etc.

using System.Net;
using System.Net.Sockets;

namespace OwaspExamples.A01;

public sealed class OutboundUrlValidator
{
    // Strongest control: an explicit allowlist of hosts the app may call.
    // Prefer this over trying to blocklist "bad" addresses.
    private static readonly HashSet<string> AllowedHosts = new(StringComparer.OrdinalIgnoreCase)
    {
        "api.partner.example.com",
        "images.cdn.example.com",
    };

    public async Task<Uri> ValidateAsync(string rawUrl, CancellationToken ct)
    {
        if (!Uri.TryCreate(rawUrl, UriKind.Absolute, out var uri))
            throw new SsrfViolationException("Malformed URL.");

        // 1. Scheme pinning — no file://, gopher://, ftp://, etc.
        if (uri.Scheme != Uri.UriSchemeHttps)
            throw new SsrfViolationException("Only https is permitted.");

        // 2. Host allowlist — the authoritative check.
        if (!AllowedHosts.Contains(uri.Host))
            throw new SsrfViolationException($"Host '{uri.Host}' is not allowlisted.");

        // 3. Resolve and verify every A/AAAA record is public. This defends
        //    against DNS entries that point an allowlisted name at an internal
        //    address (and, combined with step 4, against rebinding).
        var addresses = await Dns.GetHostAddressesAsync(uri.Host, ct);
        if (addresses.Length == 0 || addresses.Any(IsPrivateOrReserved))
            throw new SsrfViolationException("Host resolves to a non-public address.");

        return uri;
    }

    // 4. To close the DNS-rebinding TOCTOU window, make the request against
    //    the resolved IP while sending the Host/SNI for the original name,
    //    or use a SocketsHttpHandler.ConnectCallback that re-validates the
    //    address it is about to connect to:
    public static SocketsHttpHandler CreatePinnedHandler() => new()
    {
        AllowAutoRedirect = false, // redirects can re-introduce SSRF — handle manually
        ConnectCallback = async (context, ct) =>
        {
            var entries = await Dns.GetHostAddressesAsync(context.DnsEndPoint.Host, ct);
            var safe = entries.FirstOrDefault(a => !IsPrivateOrReserved(a))
                ?? throw new SsrfViolationException("Connect target is non-public.");

            var socket = new Socket(SocketType.Stream, ProtocolType.Tcp) { NoDelay = true };
            await socket.ConnectAsync(new IPEndPoint(safe, context.DnsEndPoint.Port), ct);
            return new NetworkStream(socket, ownsSocket: true);
        }
    };

    internal static bool IsPrivateOrReserved(IPAddress ip)
    {
        if (ip.IsIPv4MappedToIPv6) ip = ip.MapToIPv4();

        if (ip.AddressFamily == AddressFamily.InterNetwork)
        {
            var b = ip.GetAddressBytes();
            return b[0] == 10                                  // 10.0.0.0/8
                || (b[0] == 172 && b[1] >= 16 && b[1] <= 31)   // 172.16.0.0/12
                || (b[0] == 192 && b[1] == 168)                // 192.168.0.0/16
                || b[0] == 127                                 // loopback
                || (b[0] == 169 && b[1] == 254)                // link-local + cloud metadata
                || b[0] == 0;                                  // 0.0.0.0/8
        }

        return IPAddress.IsLoopback(ip)
            || ip.IsIPv6LinkLocal
            || ip.IsIPv6SiteLocal
            || ip.IsIPv6UniqueLocal;
    }
}

public sealed class SsrfViolationException(string message) : Exception(message);

// Usage:
//   var uri = await validator.ValidateAsync(request.WebhookUrl, ct);
//   using var client = new HttpClient(OutboundUrlValidator.CreatePinnedHandler());
//   client.Timeout = TimeSpan.FromSeconds(5); // bound resource consumption
//   var response = await client.GetAsync(uri, ct);
//
// Also enforce at the network layer (egress firewall / no route to metadata
// endpoint) — application checks are one layer, not the only one.
