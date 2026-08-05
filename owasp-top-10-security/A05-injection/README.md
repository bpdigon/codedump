# A05:2025 — Injection

**2021 mapping:** A03:2021. Covers SQL injection, XSS (cross-site scripting is
classified as injection since 2021), command injection, LDAP injection, and
ORM/expression injection.

The root cause is always the same: **untrusted data concatenated into a parser
context** (SQL text, HTML, a shell command line). The universal fix is to keep
data and code channels separate — parameters for SQL, contextual output
encoding for HTML, argument arrays for processes.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular | XSS defense: automatic contextual escaping of interpolations, `DomSanitizer` boundaries, avoiding `bypassSecurityTrust*` and direct DOM APIs. | **Yes** (DOM XSS) |
| ASP.NET Core | Parameterized data access (EF Core, Dapper, ADO.NET), server-side output encoding for server-rendered views, input validation. | **Yes** (SQLi, stored XSS at write/read) |
| SQL Server | Safe dynamic SQL (`sp_executesql`, `QUOTENAME`), least-privilege execution so a successful injection has minimal blast radius. | Yes (containment + last line) |

## Rules of thumb

1. **Parameterize everything.** EF Core LINQ and `FromSql`/interpolated APIs parameterize automatically; `FromSqlRaw` with string concatenation reintroduces SQLi.
2. **Identifiers can't be parameters** (table/column names, ORDER BY targets) — map them through a server-side allowlist, never pass them through.
3. **In Angular, the template compiler escapes for you** — the vulnerabilities live where you opt out: `[innerHTML]`, `bypassSecurityTrust*`, `ElementRef.nativeElement`, or third-party DOM libraries.
4. **Validate input as a functional filter, encode output as the security control.** Input validation (types, lengths, formats) reduces attack surface but cannot cover every context; encoding at the point of use is what actually neutralizes injection.

## Files

- `dotnet/SqlInjectionPrevention.cs` — EF Core, Dapper, ADO.NET parameterization + dynamic ORDER BY allowlist
- `sql/safe-dynamic-sql.sql` — `sp_executesql`, `QUOTENAME`, LIKE-wildcard escaping
- `angular/xss-prevention.component.ts` — sanitization boundaries, safe and unsafe patterns side by side
