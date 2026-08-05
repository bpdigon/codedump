# A10:2025 — Mishandling of Exceptional Conditions

**2021 mapping:** new category in 2025 (built from CWEs like improper error
handling, incorrect exceptional-flow behavior, fail-open defaults).

The question this category asks: **when something goes wrong, does the system
fail closed?** Failures include: swallowed exceptions that leave security
checks unevaluated, error paths that leak internals, partial writes without
rollback, fail-open authorization ("if the permission service is down, allow"),
and unhandled edge conditions (null, overflow, timeout) that skip validation.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| ASP.NET Core | Global exception handling (generic ProblemDetails out, full detail to logs), fail-closed patterns around security decisions, timeouts. | **Yes** |
| SQL Server | TRY/CATCH with THROW, `SET XACT_ABORT ON`, transactional all-or-nothing writes. | **Yes** (data consistency) |
| Angular | Centralized HTTP error interception: coherent UX on failure, no retry storms, no sensitive detail rendered. | UX + containment |

## Rules of thumb

1. **One global exception handler**; endpoint code doesn't `catch (Exception)` — a broad catch that "logs and continues" is how security checks get skipped.
2. **Exceptions cross trust boundaries as generic ProblemDetails.** Message, stack, and SQL error numbers go to the log (with correlation ID); the client gets the ID.
3. **Security decisions fail closed.** `try { authorized = Check(); } catch { authorized = true; }` is a real bug class — the catch must deny, and dependency outages of authz/feature-flag services must default to deny.
4. **Database writes are transactions with `XACT_ABORT ON`** — a mid-batch error must abort the whole unit, not leave half-written state.
5. **Every await has a timeout and cancellation path** — hung dependencies are an exceptional condition too (and a DoS vector).

## Files

- `dotnet/GlobalExceptionHandling.cs` — `IExceptionHandler` + ProblemDetails + fail-closed authorization wrapper
- `sql/transactional-error-handling.sql` — TRY/CATCH, THROW, XACT_ABORT patterns
- `angular/http-error.interceptor.ts` — centralized, bounded, user-safe error handling
