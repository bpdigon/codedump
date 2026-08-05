# A08:2025 — Software or Data Integrity Failures

**2021 mapping:** A08:2021.

Code and data whose integrity is assumed but never verified: insecure
deserialization, unsigned auto-updates, CI/CD artifacts trusted without
provenance, CDN assets loaded without integrity pins, and client-side state
the server trusts on return.

Overlaps A03 (supply chain) but is broader: A03 is *where components come
from*; A08 is *whether you verify anything before executing/trusting it*.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular | Subresource Integrity on external assets; Trusted Types to make unverified DOM sinks throw. | **Yes** (browser-side integrity) |
| ASP.NET Core | Safe deserialization (no polymorphic type resolution from input); MAC/signature verification of round-tripped client state. | **Yes** |
| CI/CD | Signed artifacts, protected branches, provenance attestations. | Yes |
| SQL Server | Migrations applied only from the versioned pipeline; no runtime schema mutation. | Supporting |

## Rules of thumb

1. **`BinaryFormatter` is banned** (removed in .NET 9; throws by default since .NET 8). Any deserializer that instantiates arbitrary types named *in the payload* is an RCE primitive — that includes `Newtonsoft.Json` with `TypeNameHandling != None`.
2. **Round-tripped state gets a MAC.** Anything you hand the client and accept back (workflow state, pagination cursors with filters, "signed" prices) is protected with `IDataProtector` or an HMAC — or better, kept server-side.
3. **SRI on every cross-origin script/style**; Trusted Types + CSP `require-trusted-types-for 'script'` turn unreviewed DOM sinks into runtime errors.
4. **The pipeline is part of the attack surface:** protected branches, required reviews, pinned actions (see A03 `ci/supply-chain.yml`), signed releases.

## Files

- `dotnet/SafeDeserialization.cs` — System.Text.Json hardening; the `TypeNameHandling` trap; MAC-protected client state
- `angular/sri-and-trusted-types.md` — SRI attributes, Angular Trusted Types policies
