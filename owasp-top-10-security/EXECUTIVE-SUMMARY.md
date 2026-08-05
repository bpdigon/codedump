# Executive Summary — OWASP Top 10:2025 for an Angular / ASP.NET Core / SQL Server Stack

**Audience:** software engineers and technical leads building SPAs with an
Angular front end, C# (ASP.NET Core 8) APIs, and SQL Server.
**Scope:** the current [OWASP Top 10:2025](https://owasp.org/Top10/2025/)
list, with a working reference implementation for each category in this
repository and an explicit statement of *which layer of the stack owns each
control*.

---

## 1. The 2025 list at a glance

| # | Category | Change vs. 2021 | Root cause in one line |
|---|---|---|---|
| A01 | Broken Access Control | Holds #1; **absorbs SSRF** (was A10:2021) | Authorization checked incompletely, or not at the resource level |
| A02 | Security Misconfiguration | Up from A05 | Framework capabilities exist but are not enforced in deployment |
| A03 | Software Supply Chain Failures | **New**; expands A06:2021 | Unverified third-party code, tooling, and build pipeline |
| A04 | Cryptographic Failures | Down from A02 | Sensitive data unencrypted, weakly hashed, or keyed from source code |
| A05 | Injection (incl. XSS) | Down from A03 | Untrusted data concatenated into a parser context (SQL, HTML, shell) |
| A06 | Insecure Design | Down from A04 | The control was never designed in; correct code, missing requirement |
| A07 | Authentication Failures | Holds #7 | Credential attacks, weak session/token validation |
| A08 | Software or Data Integrity Failures | Holds #8 | Code/data trusted without verification (deserialization, updates, round-tripped state) |
| A09 | Security Logging & Alerting Failures | Renamed (was "Monitoring") | Events unlogged — or logged with nobody alerted |
| A10 | Mishandling of Exceptional Conditions | **New** | Error paths that fail open, leak internals, or leave partial state |

## 2. The core principle: know your authoritative layer

The single most important architectural fact for this stack: **the browser is
attacker territory.** Every Angular-side control (guards, validation, hidden
buttons) is user experience; it improves usability and reduces accidental
misuse but stops no attacker who owns their own HTTP client. Each Top-10
category therefore has exactly one *authoritative* enforcement layer — the
place where the control must hold even if every other layer is bypassed —
plus supporting layers that provide defense-in-depth.

### Stack responsibility matrix

**A** = authoritative (the control must hold here) · **D** = defense-in-depth ·
**U** = UX/telemetry only · **–** = not applicable

| Category | Angular (client) | ASP.NET Core (API) | SQL Server | CI/CD & process |
|---|:---:|:---:|:---:|:---:|
| A01 Broken Access Control | U (guards hide UI) | **A** (policy + resource authz, SSRF egress validation) | D (Row-Level Security, least-privilege grants) | – |
| A02 Security Misconfiguration | D (CSP-compatible builds, no secrets in bundle) | **A** (headers, HSTS, cookies, CORS, generic errors) | **A** (surface-area reduction, TLS, no `sa`) | D (config in code review) |
| A03 Supply Chain Failures | **A** (npm lockfiles, `ignore-scripts`, audit) | **A** (NuGet lock/audit, source mapping) | D (migrations only via pipeline) | **A** (locked restores, SBOM, pinned actions) |
| A04 Cryptographic Failures | – (never crypto for confidentiality in-browser) | **A** (KDF password hashing, AES-GCM, Data Protection, Key Vault) | **A** (TDE, Always Encrypted, TLS) | D (secret scanning) |
| A05 Injection | **A** for DOM XSS (sanitizer boundaries) | **A** for SQLi (parameterization) + stored XSS | D (safe dynamic SQL, least privilege bounds blast radius) | D (SAST) |
| A06 Insecure Design | U (mirrors limits) | **A** (rate limits, server-authoritative computation, flow state machines) | D (constraints as invariants) | **A** (threat modeling, abuse cases) |
| A07 Authentication Failures | D (PKCE flow, token hygiene / BFF) | **A** (Identity config, lockout, MFA, strict JWT validation) | D (hash-only storage, isolated credential tables) | – |
| A08 Integrity Failures | **A** for browser assets (SRI, Trusted Types) | **A** (safe deserialization, MAC'd client state) | D (no runtime DDL) | **A** (signed artifacts, protected branches) |
| A09 Logging & Alerting Failures | U (error/CSP telemetry) | **A** (structured security events + alert rules) | **A** for the DB plane (SQL Audit) | D (SIEM integration) |
| A10 Exceptional Conditions | D (bounded retries, generic error UI) | **A** (global handler, fail-closed decisions, timeouts) | **A** for data consistency (`XACT_ABORT`, TRY/CATCH/THROW) | – |

**Reading the matrix:** a category with two **A**s (e.g. A03, A09) means both
layers are independently authoritative for *their* plane — SQL Audit cannot
see credential stuffing against the API, and API logs cannot see a DBA
reading `UserCredentials` directly. Neither substitutes for the other.

## 3. Highest-leverage controls (if you do only five things)

1. **Deny-by-default authorization with resource-level checks** (A01):
   `FallbackPolicy = RequireAuthenticatedUser` plus `IAuthorizationService`
   per resource — role attributes alone do not stop IDOR. →
   `A01-broken-access-control/dotnet/ResourceAuthorizationExamples.cs`
2. **Parameterize every query and audit the escape hatches** (A05): EF Core
   LINQ / `FromSql` / Dapper parameters; grep the Angular codebase for
   `bypassSecurityTrust`, `[innerHTML]`, `nativeElement`. →
   `A05-injection/`
3. **Lock the dependency graph and gate CI on audits** (A03): `npm ci` +
   `ignore-scripts`, `RestoreLockedMode` + `NuGetAudit` as errors. →
   `A03-software-supply-chain-failures/ci/supply-chain.yml`
4. **Don't hand-roll auth** (A07/A04): ASP.NET Core Identity or an external
   IdP; PBKDF2/Argon2id hashing; strict `TokenValidationParameters` with
   algorithm confinement; BFF pattern for SPA tokens. →
   `A07-authentication-failures/`
5. **Fail closed, log, and alert** (A10/A09): one global exception handler,
   security decisions that deny on evaluation failure, structured events
   with alert rules for stuffing/IDOR-scan patterns. →
   `A09-logging-alerting-failures/`, `A10-mishandling-exceptional-conditions/`

## 4. Cross-cutting observations for this stack

- **Angular's compiler is a security control.** Interpolation escaping and
  URL sanitization make reflected/DOM XSS an opt-in bug: the vulnerable
  surface is precisely the list of explicit escape hatches, which makes code
  review tractable (§A05). CSP + Trusted Types (served by the API, §A02/§A08)
  convert residual XSS into runtime errors.
- **ASP.NET Core is secure-by-default more than most stacks** — Identity's
  hashing, antiforgery, model binding, and the rate-limiting/exception-handler
  primitives are in-box. Most real-world findings are *disabled* defaults
  (audience validation off, `TrustServerCertificate=True`, developer error
  pages in prod), which is why Misconfiguration is #2.
- **SQL Server is the backstop, not the bystander.** RLS, DENY-over-GRANT
  semantics, Always Encrypted, and SQL Audit each hold even when the
  application layer is fully compromised — provided the app connects with a
  least-privilege principal rather than `sa`/`db_owner` (§A02).
- **Two categories are process, not code:** A03 and A06 are won in the
  pipeline and in design review respectively. Budget for threat modeling and
  lockfile/SBOM discipline the way you budget for tests.

## 5. Primary resources

- [OWASP Top 10:2025](https://owasp.org/Top10/2025/) — the list itself, with CWE mappings per category
- [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/) — per-topic implementation guidance; see especially the [DotNet Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/DotNet_Security_Cheat_Sheet.html)
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) — verification requirements to turn this into an audit checklist
- [Angular Security Guide](https://angular.dev/best-practices/security) — framework sanitization model, Trusted Types
- [Pragmatic Web Security: Angular and the OWASP Top 10 cheat sheet](https://pragmaticwebsecurity.com/files/cheatsheets/angularowasptop10.pdf)
- [Microsoft: ASP.NET Core security topics](https://learn.microsoft.com/aspnet/core/security/) and [SQL Server security best practices](https://learn.microsoft.com/sql/relational-databases/security/sql-server-security-best-practices)

*Repository navigation and per-category file index: see [README.md](README.md).
Review methodology for these examples: see [REVIEW-LOG.md](REVIEW-LOG.md).*
