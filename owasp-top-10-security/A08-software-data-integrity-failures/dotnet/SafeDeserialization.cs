// A08:2025 Software or Data Integrity Failures — deserialization and
// client-state integrity in .NET.

using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.DataProtection;

namespace OwaspExamples.A08;

// ---------------------------------------------------------------------------
// 1. Deserialization: the danger is letting the PAYLOAD choose the TYPE.
// ---------------------------------------------------------------------------
public static class Deserialization
{
    // ✅ System.Text.Json with explicit target types: the payload can only
    // populate properties of OrderMessage — it cannot instantiate anything else.
    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNameCaseInsensitive = true,
        // Reject payloads with fields we don't know — catches smuggled data
        // and catches US when the contract drifts.
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        // Bound depth/size guards against resource-exhaustion payloads.
        MaxDepth = 16,
    };

    public static OrderMessage Parse(string json) =>
        JsonSerializer.Deserialize<OrderMessage>(json, Options)
            ?? throw new InvalidDataException("Empty payload.");

    // ❌ NEVER: Newtonsoft.Json with TypeNameHandling.All/Auto on untrusted
    // input. The payload's "$type" field selects the CLR type to construct —
    // public gadget chains (e.g. ObjectDataProvider) turn that into remote
    // code execution:
    //
    //   JsonConvert.DeserializeObject<object>(json, new JsonSerializerSettings {
    //       TypeNameHandling = TypeNameHandling.All   // RCE primitive
    //   });
    //
    // ❌ NEVER: BinaryFormatter, SoapFormatter, NetDataContractSerializer,
    // or LosFormatter on untrusted data. BinaryFormatter throws by default in
    // .NET 8 and is deleted in .NET 9 — treat any remaining usage as a
    // vulnerability, not a compatibility chore.

    // If polymorphism over untrusted input is genuinely required, use STJ's
    // closed-world polymorphism: the discriminator maps only to types YOU
    // registered — unknown discriminators fail.
    [JsonPolymorphic(TypeDiscriminatorPropertyName = "kind",
        UnknownDerivedTypeHandling = JsonUnknownDerivedTypeHandling.FailSerialization)]
    [JsonDerivedType(typeof(CardPayment), "card")]
    [JsonDerivedType(typeof(BankTransfer), "bank")]
    public abstract record PaymentMethod;
    public sealed record CardPayment(string Last4) : PaymentMethod;
    public sealed record BankTransfer(string IbanMasked) : PaymentMethod;
}

public sealed record OrderMessage(int OrderId, string Action);

// ---------------------------------------------------------------------------
// 2. Round-tripped client state: if the client holds it and sends it back,
//    it is attacker input — unless it is tamper-evident. IDataProtector
//    (encrypt + MAC, managed keys) makes forgery detectable.
// ---------------------------------------------------------------------------
public sealed class WorkflowStateProtector(IDataProtectionProvider provider)
{
    private readonly IDataProtector _protector =
        provider.CreateProtector("WorkflowState.v1"); // purpose string isolates token types

    public string Issue(WorkflowState state) =>
        _protector.Protect(JsonSerializer.Serialize(state));

    public WorkflowState Redeem(string token)
    {
        string json;
        try
        {
            json = _protector.Unprotect(token); // throws CryptographicException on tampering
        }
        catch (System.Security.Cryptography.CryptographicException)
        {
            throw new InvalidDataException("Workflow state failed integrity check.");
        }

        var state = JsonSerializer.Deserialize<WorkflowState>(json)!;
        // Integrity ≠ freshness: also bound the token's lifetime.
        if (state.IssuedUtc < DateTime.UtcNow.AddMinutes(-30))
            throw new InvalidDataException("Workflow state expired.");
        return state;
    }
}

public sealed record WorkflowState(int Step, int OrderId, DateTime IssuedUtc);

// ---------------------------------------------------------------------------
// 3. Verifying downloaded artifacts (updates, plugins, ML models):
//    - pin an expected SHA-256 and compare with a constant-time equality, or
//    - verify a detached signature (Sigstore/cosign, Authenticode) before
//      loading. "It came from our bucket over HTTPS" is transport security,
//      not integrity — a compromised bucket serves valid TLS.
// ---------------------------------------------------------------------------
