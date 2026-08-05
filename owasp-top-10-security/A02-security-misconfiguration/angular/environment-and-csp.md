# A02 — Angular configuration hardening

## 1. Everything in the bundle is public

`environment.ts` values are compiled into JavaScript served to every visitor.
It may hold the API base URL and feature flags — never API keys, connection
strings, or credentials. Secrets live server-side; the SPA gets capability via
its authenticated session, not via embedded keys.

```ts
// environment.ts — configuration, not secrets
export const environment = {
  production: true,
  apiBaseUrl: 'https://api.example.com', // public knowledge
  // WRONG: apiKey: 'sk-live-...'  ← extractable by anyone with DevTools
};
```

## 2. Production build flags

`ng build` (production configuration is the default since Angular 12) already:

- enables template ahead-of-time compilation (no runtime template compiler →
  smaller attack surface, CSP-friendlier),
- strips `ng.probe`/debug hooks and sourcemaps,
- tree-shakes dev-only code guarded by `environment.production` checks.

Verify `angular.json` production config keeps:

```json
"configurations": {
  "production": {
    "optimization": true,
    "sourceMap": false,
    "extractLicenses": true,
    "namedChunks": false
  }
}
```

Ship sourcemaps to your error-reporting service out-of-band if needed — do not
serve them publicly.

## 3. CSP compatibility

Angular works under a strict CSP with **no `unsafe-eval`** (AOT builds don't
use `eval`). Two practical points:

- **Inline styles:** Angular's component styles are injected as `<style>`
  elements — allowed by `style-src 'self'` *only* if you use hash/nonce or
  allow the injection mechanism. From Angular 16+, set a nonce so injected
  styles carry it:

  ```html
  <!-- index.html — server templates the per-response nonce -->
  <app-root ngCspNonce="{{SERVER_GENERATED_NONCE}}"></app-root>
  ```

  and send `style-src 'self' 'nonce-{{SERVER_GENERATED_NONCE}}'`.

- **No inline scripts:** keep `index.html` free of inline `<script>` blocks so
  `script-src 'self'` holds. Analytics snippets go through allowlisted files.

The CSP itself is delivered by the web server / ASP.NET Core middleware (see
`../dotnet/SecurityHardenedPipeline.cs`) — a `<meta http-equiv>` CSP is a
fallback that cannot express `frame-ancestors` and can be neutered if markup
injection occurs above it.

## 4. Remove debug affordances

- No `console.log` of tokens/PII in production (enforce with an ESLint rule,
  e.g. `no-console` with allowlist).
- Disable Angular DevTools profiling hooks implicitly via production build.
- Do not expose a "debug mode" toggled by a query parameter — that is
  configuration an attacker controls.
