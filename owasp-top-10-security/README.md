# OWASP Top 10:2025 — Reference Implementations for Angular / C# / SQL Server

Working, annotated code examples showing how each OWASP Top 10 (2025) risk is
mitigated in a three-tier stack: **Angular 17+** (standalone APIs, functional
guards/interceptors), **ASP.NET Core 8 / C# 12**, and **SQL Server (T-SQL)**.

Start with **[EXECUTIVE-SUMMARY.md](EXECUTIVE-SUMMARY.md)** — it contains the
stack responsibility matrix showing which layer authoritatively enforces each
category. **[REVIEW-LOG.md](REVIEW-LOG.md)** documents the iterative review
the examples went through.

## How this repository is organized

```
owasp-top-10-security/
├── EXECUTIVE-SUMMARY.md          ← the deliverable: matrix + top controls + resources
├── REVIEW-LOG.md                 ← self-review iterations and findings
└── A0X-category-name/
    ├── README.md                 ← risk explained, 2021 mapping, layer table, rules of thumb
    ├── angular/                  ← client-side controls (TS/MD)
    ├── dotnet/                   ← API-side controls (C#)
    ├── sql/                      ← database-side controls (T-SQL)
    └── ci/                       ← pipeline controls (A03 only)
```

Conventions used throughout:

- **Vulnerable patterns appear commented-out** next to their safe replacement,
  marked `VULNERABLE` / `❌` — so the diff between broken and correct is visible
  in one screen. Nothing exploitable is left executable.
- Every category README states which layer is **authoritative** vs.
  **defense-in-depth** vs. **UX-only** — copy a control into the wrong layer
  and it silently stops being a security control.
- Files are reference implementations: complete enough to lift into a project,
  commented at the decision points ("why", not "what"), and cross-referenced
  where categories interact (e.g. A02's CSP ↔ A05's XSS ↔ A08's Trusted Types).

## Category index

| Category | Angular | .NET | SQL | CI |
|---|---|---|---|---|
| [A01 Broken Access Control](A01-broken-access-control/) (incl. SSRF) | `auth.guard.ts` | `ResourceAuthorizationExamples.cs` · `SsrfDefense.cs` | `row-level-security.sql` | – |
| [A02 Security Misconfiguration](A02-security-misconfiguration/) | `environment-and-csp.md` | `SecurityHardenedPipeline.cs` | `surface-area-hardening.sql` | – |
| [A03 Software Supply Chain Failures](A03-software-supply-chain-failures/) | `npm-supply-chain.md` | `nuget-supply-chain.md` | – | `supply-chain.yml` |
| [A04 Cryptographic Failures](A04-cryptographic-failures/) | (in README) | `PasswordHashing.cs` · `AesGcmFieldEncryption.cs` | `tde-and-always-encrypted.sql` | – |
| [A05 Injection](A05-injection/) (SQLi + XSS) | `xss-prevention.component.ts` | `SqlInjectionPrevention.cs` | `safe-dynamic-sql.sql` | – |
| [A06 Insecure Design](A06-insecure-design/) | (in README) | `RateLimitingAndBusinessRules.cs` | (constraints, in file comments) | – |
| [A07 Authentication Failures](A07-authentication-failures/) | `auth-token.interceptor.ts` | `IdentityHardening.cs` · `JwtValidationSetup.cs` | `credential-table.sql` | – |
| [A08 Software/Data Integrity Failures](A08-software-data-integrity-failures/) | `sri-and-trusted-types.md` | `SafeDeserialization.cs` | – | (see A03) |
| [A09 Logging & Alerting Failures](A09-logging-alerting-failures/) | `global-error-handler.ts` | `SecurityEventLogging.cs` | `sql-server-audit.sql` | – |
| [A10 Mishandling of Exceptional Conditions](A10-mishandling-exceptional-conditions/) | `http-error.interceptor.ts` | `GlobalExceptionHandling.cs` | `transactional-error-handling.sql` | – |

## Suggested reading paths

- **"I'm building a new feature"** → A06 design prompts → A01 authorization →
  A05 data handling → A09 what to log.
- **"I'm hardening an existing deployment"** → A02 pipeline/headers →
  A03 dependency gates → A07 token validation → A09/A10 error & audit paths.
- **"I'm reviewing a PR"** → each category README's *Rules of thumb* section
  is written to be usable as a review checklist (greppable escape hatches,
  required attributes, forbidden APIs).

> Versions assumed: .NET 8 (C# 12), Angular 17+ (guidance applies from 15+ for
> functional interceptors/guards, 16+ for `ngCspNonce`), SQL Server 2019+.
> The patterns, not the exact APIs, are the point — check current framework
> docs when targeting other versions.
