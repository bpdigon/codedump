// A10:2025 Mishandling of Exceptional Conditions — ASP.NET Core 8.
// Patterns: one global handler (detail to logs, generic ProblemDetails to
// clients), fail-closed security decisions, bounded external calls.

using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;

namespace OwaspExamples.A10;

// ---------------------------------------------------------------------------
// 1. Global exception handler (IExceptionHandler, .NET 8).
//    Full detail (exception, stack, SQL errors) goes to the log with a
//    correlation ID; the client receives ONLY the generic shape + that ID.
// ---------------------------------------------------------------------------
public sealed class GlobalExceptionHandler(
    ILogger<GlobalExceptionHandler> logger) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(
        HttpContext context, Exception exception, CancellationToken ct)
    {
        var correlationId = context.TraceIdentifier;

        // Everything to the log — including exception types whose Message
        // can contain connection strings or file paths.
        logger.LogError(exception,
            "Unhandled exception {CorrelationId} on {Method} {Path}",
            correlationId, context.Request.Method, context.Request.Path);

        // Nothing but the generic shape to the wire. exception.Message is
        // NEVER copied here — ODBC/EF messages leak schema and infrastructure.
        var problem = new ProblemDetails
        {
            Status = StatusCodes.Status500InternalServerError,
            Title = "An unexpected error occurred.",
            Extensions = { ["correlationId"] = correlationId },
        };

        context.Response.StatusCode = problem.Status.Value;
        await context.Response.WriteAsJsonAsync(problem, ct);
        return true; // handled — no framework fallback page
    }
}
// Registration:
//   builder.Services.AddExceptionHandler<GlobalExceptionHandler>();
//   builder.Services.AddProblemDetails();
//   app.UseExceptionHandler();

// ---------------------------------------------------------------------------
// 2. Fail-closed security decisions. The anti-pattern:
//
//      bool allowed;
//      try { allowed = await permissions.CheckAsync(user, resource); }
//      catch { allowed = true; }   // "don't break prod" — fails OPEN
//
//    Any error in the *evaluation* of a security control must produce DENY.
// ---------------------------------------------------------------------------
public sealed class FailClosedPermissionService(
    IPermissionBackend backend,
    ILogger<FailClosedPermissionService> logger)
{
    public async Task<bool> IsAllowedAsync(string userId, string resource, CancellationToken ct)
    {
        try
        {
            // Bound the dependency: a hung permission service must become a
            // (denied) timeout, not an indefinitely held request thread.
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeout.CancelAfter(TimeSpan.FromSeconds(2));

            return await backend.CheckAsync(userId, resource, timeout.Token);
        }
        // Filter semantics: if the CALLER cancelled (request aborted), let the
        // cancellation propagate — there is nothing to authorize. If OUR
        // 2-second timeout fired (OCE but ct not cancelled), or any other
        // failure occurred, fall through to deny.
        catch (Exception ex) when (ex is not OperationCanceledException || !ct.IsCancellationRequested)
        {
            // Evaluation failed -> DENY, loudly. Availability of a feature is
            // sacrificed before confidentiality of a resource.
            logger.LogError(ex,
                "Permission check failed (fail-closed deny) user={UserId} resource={Resource}",
                userId, resource);
            return false;
        }
    }
}

public interface IPermissionBackend
{
    Task<bool> CheckAsync(string userId, string resource, CancellationToken ct);
}

// ---------------------------------------------------------------------------
// 3. Expected-failure paths are results, not exceptions. Modeling "not
//    found" / "not allowed" / "invalid" as typed results forces callers to
//    handle each branch — the compiler becomes the reviewer that catches the
//    unhandled edge condition.
// ---------------------------------------------------------------------------
public abstract record FetchResult<T>
{
    public sealed record Ok(T Value) : FetchResult<T>;
    public sealed record NotFound : FetchResult<T>;
    public sealed record Denied : FetchResult<T>;
}
// Callers must switch over all cases:
//   return result switch
//   {
//       FetchResult<Doc>.Ok ok    => Results.Ok(ok.Value),
//       FetchResult<Doc>.NotFound => Results.NotFound(),
//       FetchResult<Doc>.Denied   => Results.NotFound(), // don't confirm existence (A01)
//       _                         => Results.StatusCode(500),
//   };
