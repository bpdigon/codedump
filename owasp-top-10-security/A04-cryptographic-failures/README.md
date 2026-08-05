# A04:2025 — Cryptographic Failures

**2021 mapping:** A02:2021.

Failures here are about protecting data in transit and at rest: transmitting
sensitive data in clear text, weak/homegrown algorithms, hard-coded keys,
missing encryption for regulated data, and — the most commonly exploited —
improper password storage.

## Where enforcement lives

| Layer | Role | Authoritative? |
|---|---|---|
| Angular | Enforce HTTPS-only endpoints; never implement crypto in the browser for confidentiality (the key would ship in the bundle). | Consumer only |
| ASP.NET Core | Password hashing (PBKDF2/Argon2), AES-GCM for app-level encryption, Data Protection API for tokens, key management via Key Vault. | **Yes** |
| SQL Server | TDE (at-rest, transparent), Always Encrypted (column-level, keys held by app tier), TLS for connections. | **Yes** (at rest) |

## Rules of thumb

1. **Classify first.** Encrypt what needs encrypting (PII, credentials, tokens, regulated data); don't store what you don't need.
2. **Passwords are hashed, never encrypted.** Memory-hard or iterated KDF (Argon2id / PBKDF2-SHA256 with current OWASP iteration counts), unique salt per password — never plain SHA-256/MD5.
3. **Use AEAD (AES-GCM) for application-level encryption** — authenticated encryption detects tampering; raw CBC without a MAC does not.
4. **Keys never live in code or config files.** Key Vault / environment injection, rotation supported by key IDs stored alongside ciphertext.
5. **TDE and Always Encrypted answer different threats:** TDE stops stolen disks/backups; Always Encrypted stops a curious DBA or compromised SQL instance from reading column values.

## Files

- `dotnet/PasswordHashing.cs` — modern KDF usage + why fast hashes fail
- `dotnet/AesGcmFieldEncryption.cs` — AEAD field encryption with key-ID versioning
- `sql/tde-and-always-encrypted.sql` — at-rest options and their threat models
