# A03:2025 — Software Supply Chain Failures

**2021 mapping:** expands A06:2021 (Vulnerable and Outdated Components) to
cover the whole chain: dependencies, build tooling, package registries, and
distribution. New as a named category in 2025 — #1 in the community survey.

The risk is code you run but didn't write: a vulnerable transitive NuGet/npm
package, a typosquatted or hijacked package, a compromised build step, or an
unpinned CDN asset.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular / npm | Lockfiles, `npm audit`, provenance checks, dependency review, no install scripts from untrusted packages. | **Yes** (front-end chain) |
| .NET / NuGet | Lock files, `NuGetAudit`, Central Package Management, package source mapping. | **Yes** (back-end chain) |
| CI/CD | The control point: reproducible restores, audit gates, SBOM generation, artifact signing. | **Yes** (chain of custody) |
| SQL | Applies migrations only from the reviewed, versioned pipeline — no ad-hoc scripts from third parties. | Supporting |

## Rules of thumb

1. **Pin everything, restore from lockfiles** (`package-lock.json`, `packages.lock.json`) with `--frozen`/locked mode in CI so a registry-side change cannot alter your build silently.
2. **Audit continuously, not per-release** — new CVEs land against old versions.
3. **Restrict package sources.** NuGet package source mapping and a private npm registry/proxy prevent dependency-confusion attacks where a public package shadows an internal name.
4. **Generate an SBOM per build** so "are we affected?" is a query, not an archaeology project.

## Files

- `dotnet/nuget-supply-chain.md` — lock files, NuGetAudit, Central Package Management, source mapping
- `angular/npm-supply-chain.md` — lockfile discipline, audit, `--ignore-scripts`, overrides
- `ci/supply-chain.yml` — GitHub Actions gate: locked restore, audit, SBOM
