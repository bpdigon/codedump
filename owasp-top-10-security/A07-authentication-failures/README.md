# A07:2025 — Authentication Failures

**2021 mapping:** A07:2021 (Identification and Authentication Failures).

Covers credential stuffing, brute force, weak password policy, missing MFA,
broken session management, and flawed token validation.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular | OIDC Authorization Code + PKCE client flow; token handling hygiene (memory over localStorage, or better: BFF cookie pattern); silent renewal. | Participant |
| ASP.NET Core | The identity provider integration: password policy, lockout, MFA, strict JWT validation, session/cookie lifetime. | **Yes** |
| SQL Server | Stores only password *hashes* (see A04); credential tables locked to the identity service's principal. | Storage |

## Rules of thumb

1. **Don't build auth if you can help it.** ASP.NET Core Identity or an external IdP (Entra ID, Auth0, Keycloak, Duende) gets lockout, MFA, and hashing right by default.
2. **Password policy per current NIST/OWASP:** length (12+) over composition rules; check against breached-password lists; no periodic forced rotation without cause.
3. **Lockout + rate limiting + generic errors.** "Invalid username or password" for both cases; identical timing; same response for existing/non-existing accounts on password reset.
4. **JWT validation is all-of:** signature, issuer, audience, lifetime, and algorithm confinement. Accepting `alg` from the token header is how `none`-algorithm bypasses happen.
5. **SPA token storage:** `localStorage` is readable by any XSS payload. Prefer the **BFF pattern** (tokens stay server-side; browser holds only an HttpOnly, Secure, SameSite cookie) or at minimum keep access tokens in memory with short lifetimes and refresh via HttpOnly cookie.

## Files

- `dotnet/IdentityHardening.cs` — Identity password/lockout/MFA configuration
- `dotnet/JwtValidationSetup.cs` — strict `TokenValidationParameters`
- `angular/auth-token.interceptor.ts` — attaching tokens, 401 handling, storage guidance
- `sql/credential-table.sql` — hash-only credential schema with lockout bookkeeping
