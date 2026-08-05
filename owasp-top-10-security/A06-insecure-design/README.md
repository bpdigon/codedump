# A06:2025 — Insecure Design

**2021 mapping:** A04:2021.

Insecure design is distinct from insecure implementation: a perfectly coded
feature can still be exploitable because the *design* omitted a control. A
password-recovery flow based on security questions is insecure however cleanly
it's written. These flaws can't be patched at a single line — they require the
missing control to be designed in.

## Where enforcement lives

This category is mostly **process + backend architecture**; the client and
database inherit the design rather than enforce it.

| Layer | Role |
|---|---|
| Process | Threat modeling per feature, abuse cases alongside use cases, security requirements in the definition-of-done. |
| ASP.NET Core | The enforcement point for designed limits: rate limiting, quotas, state-machine validation of multi-step flows, server-side price/total computation. |
| SQL Server | Constraints as design invariants: CHECK, UNIQUE, FK — the schema refuses states the design forbids. |
| Angular | Mirrors limits for UX; must not be the only place a business rule exists. |

## Design-review prompts (use in feature refinement)

1. *Abuse case:* "How would someone make money / gain access / cause damage with this feature exactly as specified?"
2. *Trust boundaries:* which values in this flow does the client control, and is each one re-validated server-side? (Price, quantity, role, state transitions.)
3. *Resource limits:* what stops unbounded use — per-user quota, rate limit, pagination cap, max payload size?
4. *Flow integrity:* can steps be skipped, reordered, or replayed? (Checkout without payment, OTP retried indefinitely.)
5. *Recovery paths:* password reset, account merge, and support tooling are favorite bypass routes — threat-model them like login.

## Files

- `dotnet/RateLimitingAndBusinessRules.cs` — .NET 8 rate limiter partitioned per user; server-authoritative pricing; workflow state machine
- SQL design invariants appear inline in the file header comments; see also A01 `sql/row-level-security.sql` for schema-enforced tenancy.
