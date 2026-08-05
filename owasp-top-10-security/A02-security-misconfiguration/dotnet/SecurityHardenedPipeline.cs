// A02:2025 Security Misconfiguration — hardened ASP.NET Core 8 pipeline.
// A complete Program.cs showing secure-by-default configuration: strict
// transport, security headers, hardened cookies, allowlisted CORS, and
// environment-appropriate error handling.

using Microsoft.AspNetCore.CookiePolicy;
using Microsoft.AspNetCore.HttpOverrides;

var builder = WebApplication.CreateBuilder(args);

// ---------------------------------------------------------------------------
// Kestrel: don't advertise the server implementation.
// ---------------------------------------------------------------------------
builder.WebHost.ConfigureKestrel(k => k.AddServerHeader = false);

// ---------------------------------------------------------------------------
// HSTS: browsers refuse plain-HTTP after first visit. Long max-age +
// subdomains; submit to the preload list once stable.
// ---------------------------------------------------------------------------
builder.Services.AddHsts(o =>
{
    o.MaxAge = TimeSpan.FromDays(365);
    o.IncludeSubDomains = true;
    o.Preload = true;
});

// ---------------------------------------------------------------------------
// CORS: exact origins only. Never combine AllowAnyOrigin with credentials —
// ASP.NET Core throws if you try, but wildcard-with-reflection "helpers"
// reintroduce the hole. Origins belong in configuration, not code.
// ---------------------------------------------------------------------------
builder.Services.AddCors(o => o.AddPolicy("spa", p => p
    .WithOrigins(builder.Configuration.GetSection("Cors:Origins").Get<string[]>()!)
    .WithMethods("GET", "POST", "PUT", "DELETE")
    .WithHeaders("Authorization", "Content-Type")
    .AllowCredentials()));

// ---------------------------------------------------------------------------
// Cookies: secure defaults enforced centrally so no individual cookie can
// forget them.
// ---------------------------------------------------------------------------
builder.Services.Configure<CookiePolicyOptions>(o =>
{
    o.HttpOnly = HttpOnlyPolicy.Always;            // no document.cookie access
    o.Secure = CookieSecurePolicy.Always;          // HTTPS only
    o.MinimumSameSitePolicy = SameSiteMode.Lax;    // CSRF mitigation baseline
});

var app = builder.Build();

// ---------------------------------------------------------------------------
// Error handling: generic handler is the DEFAULT; the developer exception
// page is the explicit, environment-gated exception. Never leak stack traces
// or EF query text to clients.
// ---------------------------------------------------------------------------
if (app.Environment.IsDevelopment())
{
    app.UseDeveloperExceptionPage();
}
else
{
    app.UseExceptionHandler("/error"); // returns RFC 7807 ProblemDetails, no internals
    app.UseHsts();
}

// Behind a reverse proxy, trust its forwarded scheme so HTTPS redirection
// and Secure cookies work correctly.
app.UseForwardedHeaders(new ForwardedHeadersOptions
{
    ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto
});

app.UseHttpsRedirection();

// ---------------------------------------------------------------------------
// Security headers on every response. For an API + SPA, CSP on the SPA's
// index.html is what matters most; sending a restrictive CSP on API
// responses is harmless defense-in-depth.
// ---------------------------------------------------------------------------
app.Use(async (context, next) =>
{
    var h = context.Response.Headers;
    h["X-Content-Type-Options"] = "nosniff";           // no MIME sniffing
    h["Referrer-Policy"] = "strict-origin-when-cross-origin";
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()";
    h["Cross-Origin-Opener-Policy"] = "same-origin";
    h["Cross-Origin-Resource-Policy"] = "same-origin";
    // frame-ancestors supersedes X-Frame-Options; keep both for old browsers.
    h["X-Frame-Options"] = "DENY";
    h["Content-Security-Policy"] =
        "default-src 'self'; " +
        "script-src 'self'; " +               // no 'unsafe-inline', no 'unsafe-eval'
        "style-src 'self'; " +
        "img-src 'self' data:; " +
        "connect-src 'self' https://api.example.com; " +
        "frame-ancestors 'none'; " +
        "base-uri 'self'; " +
        "form-action 'self'; " +
        "object-src 'none'";
    await next();
});

app.UseCookiePolicy();
app.UseCors("spa");

app.MapGet("/error", () => Results.Problem("An unexpected error occurred."))
   .ExcludeFromDescription();

app.Run();

// Configuration hygiene (appsettings):
// - Secrets (connection strings, signing keys) come from environment
//   variables, Azure Key Vault, or user-secrets — never committed JSON.
// - appsettings.Development.json holds relaxed settings; production values
//   are the file defaults, so a missing environment variable fails safe.
