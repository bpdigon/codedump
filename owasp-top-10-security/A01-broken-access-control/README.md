# A01:2025 — Broken Access Control

**2021 mapping:** A01:2021 (Broken Access Control) + A10:2021 (SSRF, now absorbed here).

Access control enforces that authenticated principals can only act on resources and
operations they are entitled to. Failures include IDOR (insecure direct object
references), missing function-level checks, privilege escalation, CORS
misconfiguration, and SSRF (the server being tricked into making requests on an
attacker's behalf — a server-side access control failure over network egress).

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular | Route guards / conditional UI hide unauthorized features. **UX only** — trivially bypassed via DevTools or direct API calls. | No |
| ASP.NET Core | Policy- and resource-based authorization on every endpoint; SSRF egress validation. | **Yes** |
| SQL Server | Row-Level Security and least-privilege grants as defense-in-depth if app-layer checks are bypassed or a service account is compromised. | Yes (backstop) |

## Rules of thumb

1. **Deny by default.** Require authorization globally (fallback policy); opt out explicitly with `[AllowAnonymous]`.
2. **Check the resource, not just the role.** `[Authorize(Roles="User")]` does not stop user A from loading user B's invoice. Use resource-based authorization (`IAuthorizationService`) or scope every query by the authenticated owner ID.
3. **Never trust IDs from the client** as proof of ownership — derive the principal from the validated token/cookie, never from a request field.
4. **SSRF:** validate outbound URLs against an allowlist of hosts *and* re-resolve/pin DNS; block private/link-local IP ranges.

## Files

- `dotnet/ResourceAuthorizationExamples.cs` — deny-by-default pipeline, resource-based handlers, IDOR-safe queries
- `dotnet/SsrfDefense.cs` — outbound URL allowlisting and private-range blocking
- `angular/auth.guard.ts` — route guard + role-aware UI (labeled as UX, not security)
- `sql/row-level-security.sql` — RLS predicate tied to session tenant/user context
