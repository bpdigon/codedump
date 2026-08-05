# A02:2025 — Security Misconfiguration

**2021 mapping:** A05:2021, moved up to #2 in 2025.

Misconfiguration is the gap between what the framework *can* enforce and what
your deployment actually enforces: verbose errors in production, missing
security headers, permissive CORS, default accounts, unnecessary features
enabled, cookies without `Secure`/`HttpOnly`/`SameSite`.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular | Ships the CSP-compatible build; keeps secrets and debug tooling out of production bundles; environment separation. | Shared |
| ASP.NET Core | Emits security headers, HSTS, hardened cookies; hides stack traces; strict CORS. | **Yes** |
| SQL Server | Surface-area reduction: disable `xp_cmdshell`, drop sample DBs, least-privilege logins, no `sa` usage by apps. | Yes |

## Rules of thumb

1. **Fail closed on environment detection** — production behavior (generic errors, HSTS) must be the default; developer conveniences are the opt-in.
2. **Headers are cheap, ship all of them:** `Content-Security-Policy`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS. Remove `Server`/`X-Powered-By`.
3. **CORS is an allowlist of exact origins**, never `*` with credentials.
4. **Anything in an Angular bundle is public.** `environment.ts` is configuration, not a secret store.

## Files

- `dotnet/SecurityHardenedPipeline.cs` — full `Program.cs` hardening: headers, HSTS, cookies, CORS, error handling
- `angular/environment-and-csp.md` — CSP-compatible builds, environment separation, prod build flags
- `sql/surface-area-hardening.sql` — disabling dangerous features, least-privilege login setup
