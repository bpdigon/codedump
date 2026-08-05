// A06:2025 Insecure Design — designed-in limits and server-authoritative
// business rules (ASP.NET Core 8).
//
// Three patterns that fix common design flaws:
//   1. Resource limits (rate limiting) — the design says "a user cannot do X
//      unbounded times"; the middleware enforces it.
//   2. Server-authoritative computation — the client displays prices, it
//      never *decides* them.
//   3. Flow state machines — multi-step processes validate transitions, so
//      steps cannot be skipped or replayed.

using System.Security.Claims;
using System.Threading.RateLimiting;
using Microsoft.AspNetCore.RateLimiting;

namespace OwaspExamples.A06;

// ---------------------------------------------------------------------------
// 1. Rate limiting, partitioned by authenticated user (falls back to IP for
//    anonymous traffic). Protects credential endpoints, expensive queries,
//    and per-user quotas.
// ---------------------------------------------------------------------------
public static class RateLimitSetup
{
    public static void Configure(WebApplicationBuilder builder)
    {
        builder.Services.AddRateLimiter(o =>
        {
            o.RejectionStatusCode = StatusCodes.Status429TooManyRequests;

            // Strict policy for authentication endpoints: 5 attempts/minute
            // per client — slows online password guessing (pairs with the
            // account lockout in A07).
            o.AddPolicy("auth", ctx => RateLimitPartition.GetFixedWindowLimiter(
                partitionKey: ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
                _ => new FixedWindowRateLimiterOptions
                {
                    PermitLimit = 5,
                    Window = TimeSpan.FromMinutes(1),
                }));

            // General API policy: token bucket per user id.
            o.AddPolicy("api", ctx => RateLimitPartition.GetTokenBucketLimiter(
                partitionKey: ctx.User.FindFirstValue(ClaimTypes.NameIdentifier)
                              ?? ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
                _ => new TokenBucketRateLimiterOptions
                {
                    TokenLimit = 100,
                    TokensPerPeriod = 20,
                    ReplenishmentPeriod = TimeSpan.FromSeconds(10),
                    QueueLimit = 0, // reject, don't queue — bounded memory
                }));
        });
    }
    // Pipeline: app.UseRateLimiter();
    // Endpoint: app.MapPost("/api/login", ...).RequireRateLimiting("auth");
}

// ---------------------------------------------------------------------------
// 2. Server-authoritative pricing. The classic design flaw: the checkout DTO
//    includes a client-computed total, and the server bills it.
// ---------------------------------------------------------------------------
public sealed record CheckoutRequest(List<CheckoutLine> Lines);
public sealed record CheckoutLine(int ProductId, int Quantity);
// Note what the DTO does NOT contain: no UnitPrice, no Total, no DiscountPct.
// The client cannot send what the server would be tempted to trust.

public sealed class CheckoutService(IProductCatalog catalog)
{
    public async Task<decimal> ComputeTotalAsync(CheckoutRequest request)
    {
        if (request.Lines.Count is 0 or > 100)
            throw new BusinessRuleException("Order must contain 1–100 lines.");

        decimal total = 0m;
        foreach (var line in request.Lines)
        {
            if (line.Quantity is < 1 or > 999)
                throw new BusinessRuleException("Quantity out of range.");

            // Price is read from the catalog at checkout time — never from
            // the request, never from a hidden form field.
            var price = await catalog.GetCurrentPriceAsync(line.ProductId)
                ?? throw new BusinessRuleException("Unknown product.");
            total += price * line.Quantity;
        }
        return total;
    }
}

// ---------------------------------------------------------------------------
// 3. Flow integrity: order fulfillment as an explicit state machine. An
//    attacker replaying "POST /orders/{id}/ship" cannot skip payment because
//    the transition table forbids it — and the DB check constraint
//    (ALTER TABLE Orders ADD CONSTRAINT CK_Orders_Status CHECK (Status IN (...)))
//    plus optimistic concurrency (rowversion) backstop the app logic.
// ---------------------------------------------------------------------------
public enum OrderStatus { Draft, Submitted, Paid, Shipped, Cancelled }

public static class OrderStateMachine
{
    private static readonly Dictionary<OrderStatus, OrderStatus[]> Allowed = new()
    {
        [OrderStatus.Draft]     = [OrderStatus.Submitted, OrderStatus.Cancelled],
        [OrderStatus.Submitted] = [OrderStatus.Paid, OrderStatus.Cancelled],
        [OrderStatus.Paid]      = [OrderStatus.Shipped],
        [OrderStatus.Shipped]   = [],
        [OrderStatus.Cancelled] = [],
    };

    public static void EnsureTransition(OrderStatus from, OrderStatus to)
    {
        if (!Allowed[from].Contains(to))
            throw new BusinessRuleException($"Cannot move order from {from} to {to}.");
    }
}

public interface IProductCatalog
{
    Task<decimal?> GetCurrentPriceAsync(int productId);
}

public sealed class BusinessRuleException(string message) : Exception(message);
