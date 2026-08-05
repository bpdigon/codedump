// A09:2025 Security Logging and Alerting Failures — structured security
// events in ASP.NET Core.
//
// Goals: every security-relevant decision emits a queryable event; user input
// cannot forge log lines; event IDs give the SIEM stable hooks for alerts.

using System.Security.Claims;

namespace OwaspExamples.A09;

// ---------------------------------------------------------------------------
// Stable event IDs — alert rules key on these, so they are part of the
// public contract of the service (don't renumber casually).
// ---------------------------------------------------------------------------
public static class SecurityEvents
{
    public static readonly EventId LoginSucceeded   = new(4624, "LoginSucceeded");
    public static readonly EventId LoginFailed      = new(4625, "LoginFailed");
    public static readonly EventId AccountLockedOut = new(4740, "AccountLockedOut");
    public static readonly EventId AuthzDenied      = new(4656, "AuthorizationDenied");
    public static readonly EventId PasswordChanged  = new(4723, "PasswordChanged");
    public static readonly EventId AdminAction      = new(4670, "AdminAction");
    public static readonly EventId ValidationReject = new(4657, "InputValidationRejected");
}

public sealed class SecurityAuditLogger(ILogger<SecurityAuditLogger> logger)
{
    // Structured template: properties become indexed fields in the sink
    // (Seq/ELK/Sentinel), so "failed logins per IP over 10 min" is a query.
    public void LoginFailed(string usernameAttempted, string sourceIp) =>
        logger.LogWarning(SecurityEvents.LoginFailed,
            "Login failed for {Username} from {SourceIp}",
            Neutralize(usernameAttempted), sourceIp);
    // Note: the attempted USERNAME is logged; the attempted PASSWORD never is.

    public void AuthorizationDenied(ClaimsPrincipal user, string resource, string action) =>
        logger.LogWarning(SecurityEvents.AuthzDenied,
            "User {UserId} denied {Action} on {Resource}",
            user.FindFirstValue(ClaimTypes.NameIdentifier) ?? "anonymous",
            action, Neutralize(resource));

    public void AdminAction(ClaimsPrincipal admin, string action, string targetId) =>
        logger.LogInformation(SecurityEvents.AdminAction,
            "Admin {AdminId} performed {AdminActionName} on {TargetId}",
            admin.FindFirstValue(ClaimTypes.NameIdentifier), action, Neutralize(targetId));

    // -----------------------------------------------------------------------
    // Log-forging defense: user-controlled text with embedded CR/LF can
    // fabricate whole log lines ("...\n2026-08-05 INFO Admin login ok").
    // Structured sinks largely defuse this, but flat-file/console targets
    // don't — neutralize at the boundary.
    // -----------------------------------------------------------------------
    private static string Neutralize(string value)
    {
        var trimmed = value.Length <= 200 ? value : value[..200]; // bound field size
        return trimmed.Replace("\r", "\\r").Replace("\n", "\\n").Replace("\t", "\\t");
    }
}

// ---------------------------------------------------------------------------
// Middleware: authorization denials are often invisible because the request
// "just 403s". Surface every one — a burst of 403/404 on object IDs from one
// principal is the signature of IDOR scanning.
// ---------------------------------------------------------------------------
public sealed class AuthzDenialLoggingMiddleware(RequestDelegate next)
{
    public async Task InvokeAsync(HttpContext context, SecurityAuditLogger audit)
    {
        await next(context);

        if (context.Response.StatusCode is StatusCodes.Status403Forbidden)
        {
            audit.AuthorizationDenied(context.User,
                resource: context.Request.Path,
                action: context.Request.Method);
        }
    }
}

// ---------------------------------------------------------------------------
// Alerting is the point (the 2025 rename). Wire the sink to rules such as:
//   - >= 10 LoginFailed for one account in 5 min          -> lockout working? page on bypass
//   - >= 50 LoginFailed across accounts from one IP       -> credential stuffing
//   - >= 20 AuthzDenied for one user in 5 min             -> IDOR probing
//   - Any AdminAction outside business hours              -> review
//   - LoginSucceeded following N failures for same account -> possible success after stuffing
// Ship logs to an append-only store the app identity cannot delete from;
// include a correlation/trace ID (Activity.Current.Id) on every event so a
// security event links to its full request trace.
// ---------------------------------------------------------------------------
