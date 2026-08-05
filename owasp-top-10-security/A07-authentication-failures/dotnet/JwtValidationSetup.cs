// A07:2025 Authentication Failures — strict JWT bearer validation.
//
// Most real-world JWT vulnerabilities are validation-configuration bugs on
// the resource server: missing audience checks, unbounded clock skew,
// or accepting whatever `alg` the token header claims.

using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.IdentityModel.Tokens;

namespace OwaspExamples.A07;

public static class JwtSetup
{
    public static void Configure(WebApplicationBuilder builder)
    {
        builder.Services
            .AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
            .AddJwtBearer(o =>
            {
                // Keys/issuer metadata pulled from the IdP's OIDC discovery
                // document over HTTPS; signing-key rollover handled for you.
                o.Authority = "https://idp.example.com";
                o.RequireHttpsMetadata = true;

                o.TokenValidationParameters = new TokenValidationParameters
                {
                    // ALL of these must be true — each disabled check is a
                    // separate published attack class.
                    ValidateIssuer = true,
                    ValidIssuer = "https://idp.example.com",

                    ValidateAudience = true,
                    ValidAudience = "api://orders-api",
                    // Without audience validation, any token minted by the
                    // IdP for ANY app in the org is accepted here.

                    ValidateLifetime = true,
                    RequireExpirationTime = true,
                    ClockSkew = TimeSpan.FromSeconds(30), // default is 5 min — tighten it

                    ValidateIssuerSigningKey = true,

                    // Algorithm confinement: never let the token pick. This
                    // kills alg=none and RS256->HS256 key-confusion attacks.
                    ValidAlgorithms = [SecurityAlgorithms.RsaSha256],
                };

                // Token type confinement (JWT profile for access tokens):
                // refuse id_tokens or refresh tokens presented as access tokens.
                o.TokenValidationParameters.ValidTypes = ["at+jwt"];
            });

        builder.Services.AddAuthorization();
    }
}

// Additional practices:
// - Keep access tokens SHORT-LIVED (5–15 min). Revocation of a bearer JWT is
//   otherwise impossible without a denylist; short lifetime bounds exposure.
// - Refresh tokens: one-time-use with rotation; reuse of a rotated refresh
//   token indicates theft — revoke the whole grant family (OAuth 2.1 guidance).
// - Never put secrets or PII in JWT claims; payloads are only base64url-encoded.
// - The resource server does authZ on claims it validated itself — it never
//   trusts scopes/roles from a request header added by an upstream proxy
//   unless that hop is itself authenticated (mTLS/service mesh).
