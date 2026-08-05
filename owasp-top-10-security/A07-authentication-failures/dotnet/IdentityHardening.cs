// A07:2025 Authentication Failures — hardening ASP.NET Core Identity.

using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Identity.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore;

namespace OwaspExamples.A07;

public static class IdentitySetup
{
    public static void Configure(WebApplicationBuilder builder)
    {
        builder.Services
            .AddIdentity<IdentityUser, IdentityRole>(o =>
            {
                // ---- Password policy: length over composition (NIST 800-63B).
                o.Password.RequiredLength = 12;
                o.Password.RequireDigit = false;        // composition rules push users
                o.Password.RequireUppercase = false;    // toward predictable patterns;
                o.Password.RequireNonAlphanumeric = false; // length + breach-check win
                o.Password.RequiredUniqueChars = 5;

                // ---- Lockout: slows online guessing (offline cracking is
                // handled by the KDF, see A04).
                o.Lockout.MaxFailedAccessAttempts = 5;
                o.Lockout.DefaultLockoutTimeSpan = TimeSpan.FromMinutes(15);
                o.Lockout.AllowedForNewUsers = true;

                // ---- Require confirmed contact point before sign-in.
                o.SignIn.RequireConfirmedEmail = true;

                o.User.RequireUniqueEmail = true;
            })
            .AddEntityFrameworkStores<AuthDbContext>()
            .AddDefaultTokenProviders(); // email-confirm / reset / TOTP tokens

        // Session cookie hygiene.
        builder.Services.ConfigureApplicationCookie(o =>
        {
            o.Cookie.HttpOnly = true;                    // invisible to script
            o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
            o.Cookie.SameSite = SameSiteMode.Lax;        // Strict if no cross-site entry links
            o.ExpireTimeSpan = TimeSpan.FromHours(1);    // absolute-ish lifetime
            o.SlidingExpiration = true;
            o.LoginPath = "/account/login";
            // Session fixation: Identity issues a NEW cookie on sign-in and
            // stamps a SecurityStamp; changing the password invalidates
            // existing sessions after ValidationInterval:
        });
        builder.Services.Configure<SecurityStampValidatorOptions>(o =>
            o.ValidationInterval = TimeSpan.FromMinutes(5));
    }
}

// ---------------------------------------------------------------------------
// Breached-password check: reject passwords found in known corpora.
// Implemented as a custom validator; production implementations call the
// HaveIBeenPwned k-anonymity range API (only the SHA-1 prefix leaves the app).
// ---------------------------------------------------------------------------
public sealed class BreachedPasswordValidator<TUser>(IBreachCorpus corpus)
    : IPasswordValidator<TUser> where TUser : class
{
    public async Task<IdentityResult> ValidateAsync(
        UserManager<TUser> manager, TUser user, string? password)
    {
        if (password is not null && await corpus.IsBreachedAsync(password))
        {
            return IdentityResult.Failed(new IdentityError
            {
                Code = "BreachedPassword",
                Description = "This password has appeared in a data breach; choose another.",
            });
        }
        return IdentityResult.Success;
    }
}

public interface IBreachCorpus { Task<bool> IsBreachedAsync(string password); }

// ---------------------------------------------------------------------------
// Login handler notes (anti-enumeration):
//   var result = await signInManager.PasswordSignInAsync(
//       userName, password, isPersistent: false,
//       lockoutOnFailure: true);            // <- without this, lockout never counts
//
//   - One generic failure message for unknown-user AND wrong-password.
//   - Password reset always responds "If that account exists, an email was
//     sent" — same status code, similar latency, for both branches.
//   - MFA: result.RequiresTwoFactor routes to TOTP/WebAuthn verification;
//     enable via userManager.SetTwoFactorEnabledAsync. Prefer WebAuthn/passkeys
//     (phishing-resistant) over SMS.
//   - Log every failure and lockout with user + IP (see A09) so credential
//     stuffing is visible while it happens.
// ---------------------------------------------------------------------------
public sealed class AuthDbContext(DbContextOptions<AuthDbContext> options)
    : IdentityDbContext<IdentityUser>(options);
