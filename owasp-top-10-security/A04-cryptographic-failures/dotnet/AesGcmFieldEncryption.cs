// A04:2025 Cryptographic Failures — application-level field encryption.
//
// AES-GCM is an AEAD cipher: it provides confidentiality AND integrity in one
// primitive. Classic mistakes it prevents/replaces:
//   - AES-CBC without an HMAC (malleable; padding-oracle attacks)
//   - AES-ECB (identical plaintext blocks → identical ciphertext blocks)
//   - static or reused IVs (catastrophic for GCM specifically)

using System.Security.Cryptography;
using System.Text;

namespace OwaspExamples.A04;

public sealed class FieldEncryptor
{
    private const int NonceSize = 12;  // 96-bit nonce, GCM standard
    private const int TagSize = 16;    // 128-bit auth tag

    // Keys come from a secret manager (Azure Key Vault, AWS KMS, HashiCorp
    // Vault) at startup — never from source or appsettings.json. The key ID
    // is stored with each ciphertext so keys can rotate without re-encrypting
    // everything at once.
    private readonly IReadOnlyDictionary<string, byte[]> _keysById;
    private readonly string _currentKeyId;

    public FieldEncryptor(IReadOnlyDictionary<string, byte[]> keysById, string currentKeyId)
    {
        _keysById = keysById;
        _currentKeyId = currentKeyId;
    }

    /// Output layout: keyId | '.' | base64( nonce || tag || ciphertext )
    public string Encrypt(string plaintext)
    {
        byte[] key = _keysById[_currentKeyId];
        byte[] nonce = RandomNumberGenerator.GetBytes(NonceSize); // fresh per message — never reuse with same key
        byte[] plainBytes = Encoding.UTF8.GetBytes(plaintext);
        byte[] cipher = new byte[plainBytes.Length];
        byte[] tag = new byte[TagSize];

        using var aes = new AesGcm(key, TagSize);
        aes.Encrypt(nonce, plainBytes, cipher, tag);

        byte[] packed = new byte[NonceSize + TagSize + cipher.Length];
        nonce.CopyTo(packed, 0);
        tag.CopyTo(packed, NonceSize);
        cipher.CopyTo(packed, NonceSize + TagSize);

        return $"{_currentKeyId}.{Convert.ToBase64String(packed)}";
    }

    public string Decrypt(string stored)
    {
        int sep = stored.IndexOf('.');
        string keyId = stored[..sep];
        byte[] packed = Convert.FromBase64String(stored[(sep + 1)..]);

        // Old key IDs stay resolvable until their data is re-encrypted.
        byte[] key = _keysById[keyId];
        var nonce = packed.AsSpan(0, NonceSize);
        var tag = packed.AsSpan(NonceSize, TagSize);
        var cipher = packed.AsSpan(NonceSize + TagSize);
        byte[] plain = new byte[cipher.Length];

        using var aes = new AesGcm(key, TagSize);
        // Throws AuthenticationTagMismatchException on ANY tampering —
        // fail closed; never return partially-decrypted data.
        aes.Decrypt(nonce, cipher, tag, plain);

        return Encoding.UTF8.GetString(plain);
    }
}

// When NOT to hand-roll even this much:
// - Protecting framework artifacts (auth cookies, antiforgery tokens, reset
//   tokens): use ASP.NET Core Data Protection (IDataProtector) — it manages
//   keys and rotation for you:
//
//     var protector = provider.CreateProtector("PasswordReset.v1");
//     string token = protector.Protect(payload);          // encrypt+MAC
//     string payload = protector.Unprotect(token);        // throws if forged
//
//   In a web farm, persist the key ring to shared storage and protect it
//   with a KMS key (PersistKeysToAzureBlobStorage + ProtectKeysWithAzureKeyVault).
