# Phase 3 — Iterative self-review log

Method: after the initial implementation pass, each iteration re-read every
file against a fixed rubric — (a) technical correctness against current API
surfaces (.NET 8, Angular 17+, SQL Server 2019+), (b) security accuracy of
claims, (c) internal consistency of cross-references between categories,
(d) no unverifiable facts presented as authoritative. Iterations continued
until a pass produced no findings.

## Iteration 1 — correctness findings (fixed)

| File | Finding | Fix |
|---|---|---|
| `A05/dotnet/SqlInjectionPrevention.cs` | `ListSorted` used blocking `ContinueWith(t => t.Result...)` — deadlock-prone anti-pattern in a security reference | Rewritten `async/await` |
| `A05/dotnet/SqlInjectionPrevention.cs` | `SearchInterpolated` omitted the LIKE-wildcard escaping the sibling methods apply, an inconsistency a reader could copy | Escape applied in the interpolated parameter |
| `A05/angular/xss-prevention.component.ts` | Magic number `1 /* SecurityContext.HTML */` instead of the real enum | Imported `SecurityContext` from `@angular/core` |
| `A07/dotnet/IdentityHardening.cs` | Fabricated `IdentityDbContextStub` placeholder type | Replaced with real `IdentityDbContext<IdentityUser>` base class |
| `A10/angular/http-error.interceptor.ts` | Dead no-op pipe operator; comment referenced a `catchError` that wasn't present | Rewrote with an actual `catchError` mapping raw errors to a whitelisted `UiError` shape |
| `A03/ci/supply-chain.yml` | Pinned action SHAs stated as authoritative without provenance | Marked illustrative with instructions to resolve real SHAs and let Dependabot maintain them |

## Iteration 2 — consistency findings (fixed)

| File | Finding | Fix |
|---|---|---|
| `A05/angular/xss-prevention.component.ts` | `viewChild('container')` referenced a template ref that did not exist in the template | Added `<div #container></div>` |
| `A10/dotnet/GlobalExceptionHandling.cs` | Exception-filter semantics (caller cancellation vs. internal timeout) too subtle to leave unexplained in reference code | Added filter-semantics comment |
| Cross-references | Verified every relative path and filename cited in the 10 READMEs and inter-category callouts (A02↔A05 CSP, A03↔A08 supply chain/SRI, A04↔A07 hashing, A06↔A07 rate limit/lockout, A09↔A10 correlation IDs) resolves to a real file | No dangling references found |

## Iteration 3 — clean pass

Re-read of all categories after iterations 1–2 produced no further findings.
API usages spot-verified: `AesGcm(key, tagSizeInBytes)` ctor (.NET 8),
`JsonUnmappedMemberHandling`/`JsonPolymorphic` (STJ 8), `IExceptionHandler`
(.NET 8), `TokenValidationParameters.ValidAlgorithms`/`ValidTypes`,
`RateLimitPartition.GetTokenBucketLimiter`, `sp_set_session_context`
`@read_only`, `CREATE SECURITY POLICY` FILTER/BLOCK predicates, `ngCspNonce`
(Angular 16+), functional interceptors/`canMatch` guards (Angular 15+).
