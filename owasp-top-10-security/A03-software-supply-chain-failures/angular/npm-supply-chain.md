# A03 — npm supply-chain hardening (Angular)

## 1. Lockfile discipline

- Commit `package-lock.json`; CI installs with `npm ci` (never `npm install`),
  which fails if the lockfile and `package.json` disagree and installs exactly
  the locked graph.
- Review lockfile diffs in PRs — a resolved-URL change to an unexpected
  registry is a red flag.

## 2. Block install scripts

Most npm supply-chain compromises execute via `postinstall`. Disable scripts
by default and allowlist the few packages that genuinely need them:

```ini
# .npmrc (committed)
ignore-scripts=true
audit=true
fund=false
save-exact=true          # new deps pinned to exact versions, no ^ ranges
```

Angular CLI itself does not require install scripts to build. For packages
that do (rare native deps), run their scripts explicitly and deliberately:
`npm rebuild <pkg>` in a controlled CI step.

## 3. Audit and update cadence

```bash
npm audit --omit=dev --audit-level=high   # gate CI on runtime deps
npx ng update                              # framework-aware, migration-running updates
npm outdated                               # drift report
```

`overrides` in `package.json` force-patches a vulnerable transitive dependency
when the direct dependency hasn't updated yet:

```json
{
  "overrides": {
    "vulnerable-transitive-pkg": "1.2.4"
  }
}
```

Treat overrides as temporary — remove them when upstream catches up.

## 4. Registry controls

- Point `.npmrc` at a private proxy registry (Verdaccio, Artifactory, GitHub
  Packages) that caches and quarantines new upstream versions.
- Scope internal packages (`@mycompany/...`) and map the scope to the private
  registry — same dependency-confusion defense as NuGet source mapping.
- Prefer packages publishing with **npm provenance** (Sigstore attestation
  linking the tarball to its source repo and build).

## 5. Third-party scripts at runtime

Anything loaded from a CDN at runtime is a supply-chain dependency your
lockfile never sees. Prefer bundling; if a CDN script is unavoidable, pin it
with Subresource Integrity (see A08 `sri-and-trusted-types.md`) and constrain
it with CSP `script-src`.
