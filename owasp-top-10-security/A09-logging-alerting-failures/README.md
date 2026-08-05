# A09:2025 — Security Logging and Alerting Failures

**2021 mapping:** A09:2021 (Logging and *Monitoring* Failures) — renamed to
stress that logs nobody is alerted on are archaeology, not defense. Median
breach dwell time is measured in weeks; the failure is not "no logs" but "no
one was told."

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| ASP.NET Core | Emits structured security events (auth success/failure, authz denials, validation rejects, high-value operations) to a centralized sink with alert rules. | **Yes** |
| SQL Server | SQL Server Audit for direct-to-DB access: who touched sensitive tables outside the app path, permission changes, failed logins. | **Yes** (DB plane) |
| Angular | Global error reporting for client-side anomalies (CSP violation reports, unexpected errors) — telemetry, never a security log of record. | Telemetry only |

## What to log (and not)

**Log:** login success/failure with account + source IP, lockouts, password
and MFA changes, authorization denials, token validation failures, admin and
high-value business actions, input validation rejections at trust boundaries.

**Never log:** passwords (even failed guesses — they're usually one typo from
real), session tokens, full card numbers/secrets, or enough PII to make the
log itself the breach. Log user IDs, not payloads.

## Rules of thumb

1. **Structured events, not prose** — `logger.LogWarning("login_failed user={UserId} ip={Ip}")` is queryable; string-interpolated prose is not (and defeats log-injection protection).
2. **Neutralize user input in logs.** CRLF injection into a log line forges entries; encode or strip newlines from anything user-controlled.
3. **Alert on patterns, not events:** N failed logins across M accounts from one IP (stuffing), authz denials spiking for one user (IDOR scanning), impossible travel.
4. **Logs are an integrity target** (attackers erase their tracks): append-only sink, restricted delete rights, retention per policy.

## Files

- `dotnet/SecurityEventLogging.cs` — structured audit events, log-forging neutralization, alertable event IDs
- `sql/sql-server-audit.sql` — server + database audit specs for sensitive objects
- `angular/global-error-handler.ts` — client error/CSP reporting without leaking PII
