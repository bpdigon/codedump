// A04:2025 Cryptographic Failures — password storage in .NET 8.
//
// Passwords are verified, never decrypted, so they are hashed with a slow,
// salted key-derivation function. Fast digests (MD5/SHA-1/SHA-256) are
// GPU-crackable at billions of guesses/second and are never acceptable,
// salted or not.

using System.Security.Cryptography;
using Microsoft.AspNetCore.Identity;

namespace OwaspExamples.A04;

// ---------------------------------------------------------------------------
// Option 1 (preferred when using ASP.NET Core Identity): the built-in hasher.
// Identity v3 format = PBKDF2-HMAC-SHA512, 128-bit random salt, with the
// iteration count stored in the hash so it can be raised over time.
// ---------------------------------------------------------------------------
public static class IdentityHasherSetup
{
    public static void Configure(IServiceCollection services)
    {
        services.Configure<PasswordHasherOptions>(o =>
        {
            o.CompatibilityMode = PasswordHasherCompatibilityMode.IdentityV3;
            o.IterationCount = 210_000; // OWASP 2024+ guidance for PBKDF2-SHA512
        });
    }
}

// ---------------------------------------------------------------------------
// Option 2: explicit PBKDF2 for systems not using Identity. The format string
// embeds algorithm, iterations, salt, and hash so parameters can evolve
// without breaking stored values.
// ---------------------------------------------------------------------------
public static class PasswordHasher
{
    private const int SaltSize = 16;        // 128-bit random salt per password
    private const int HashSize = 32;        // 256-bit derived key
    private const int Iterations = 210_000;
    private static readonly HashAlgorithmName Algorithm = HashAlgorithmName.SHA512;

    public static string Hash(string password)
    {
        byte[] salt = RandomNumberGenerator.GetBytes(SaltSize);
        byte[] hash = Rfc2898DeriveBytes.Pbkdf2(password, salt, Iterations, Algorithm, HashSize);

        return $"pbkdf2-sha512${Iterations}${Convert.ToBase64String(salt)}${Convert.ToBase64String(hash)}";
    }

    public static bool Verify(string password, string stored)
    {
        var parts = stored.Split('$');
        if (parts.Length != 4 || parts[0] != "pbkdf2-sha512") return false;

        int iterations = int.Parse(parts[1]);
        byte[] salt = Convert.FromBase64String(parts[2]);
        byte[] expected = Convert.FromBase64String(parts[3]);

        byte[] actual = Rfc2898DeriveBytes.Pbkdf2(password, salt, iterations, Algorithm, expected.Length);

        // Constant-time comparison — a byte-by-byte early-exit compare leaks
        // how many leading bytes matched via timing.
        return CryptographicOperations.FixedTimeEquals(actual, expected);
    }
}

// Notes:
// - Argon2id is OWASP's first choice (memory-hard, GPU-resistant). .NET has
//   no in-box implementation; use a maintained library (e.g. Isopoh or
//   libsodium bindings) with m=19 MiB, t=2, p=1 as the current baseline.
// - Upgrade path: on successful login, if the stored iteration count is below
//   the current target, re-hash with the new parameters and update the row.
// - Rate-limit and lock out login attempts (see A07) — hashing slows offline
//   cracking; lockout slows online guessing. You need both.
