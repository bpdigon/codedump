# A08 — Browser-side integrity: SRI and Trusted Types

## 1. Subresource Integrity (SRI)

Any script/style loaded from an origin you don't build yourself is executed
sight-unseen on every page view. SRI pins the exact bytes:

```html
<script
  src="https://cdn.example.com/widget/3.2.1/widget.min.js"
  integrity="sha384-oqVuAfXRKap7fdgcCY5uykM6+R9GqQ8K/uxy9rx7HNQlGYl1kPzQho1wx4JwY8wC"
  crossorigin="anonymous"></script>
```

If the CDN is compromised and the file changes by one byte, the browser
refuses to execute it. Rules:

- Pin **versioned** URLs (`/3.2.1/`), never `/latest/` — SRI on a mutable URL
  just breaks your page when the file legitimately changes.
- Generate the hash at build time:
  `openssl dgst -sha384 -binary widget.min.js | openssl base64 -A`
- First preference is still: **bundle it** — then your lockfile + build
  pipeline (A03) own its integrity and SRI is unnecessary.

For your own Angular bundles served from a different asset domain, the CLI
can emit SRI automatically: `ng build --subresource-integrity`.

## 2. Trusted Types

Trusted Types make dangerous DOM sinks (`innerHTML`, `eval`,
`script.src = ...`) reject plain strings at the platform level — only typed,
policy-produced values pass. Latent DOM-XSS becomes a thrown
`TypeError` you see in testing.

Enable via CSP (served by the backend):

```
Content-Security-Policy:
  require-trusted-types-for 'script';
  trusted-types angular angular#bundler;
```

Angular ships Trusted Types policies:

| Policy | Purpose |
|---|---|
| `angular` | The framework's own sanitized DOM writes |
| `angular#bundler` | CLI lazy-chunk loading |
| `angular#unsafe-bypass` | Required only if the app calls `bypassSecurityTrust*` — allowing it re-opens exactly those call sites, so treat its presence in the header as a code smell to burn down |

Rollout path: start with `Content-Security-Policy-Report-Only` + a
`report-to` endpoint, fix the violations (usually third-party libs writing
HTML), then enforce.

## 3. Client state integrity

Never trust round-tripped state from Web Storage or hidden fields: signals
like `isAdmin`, cart totals, or workflow steps kept client-side are
attacker-writable. Keep authoritative state server-side, or hand out
MAC-protected blobs (see `../dotnet/SafeDeserialization.cs`) that the API
verifies on return.
