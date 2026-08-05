// A01:2025 Broken Access Control — ASP.NET Core 8
// Demonstrates: deny-by-default authorization, resource-based authorization
// (anti-IDOR), and ownership-scoped queries.

using System.Security.Claims;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace OwaspExamples.A01;

// ---------------------------------------------------------------------------
// 1. Deny by default: a fallback policy makes every endpoint require an
//    authenticated user unless it explicitly opts out with [AllowAnonymous].
//    A forgotten [Authorize] attribute is no longer an exploitable hole.
// ---------------------------------------------------------------------------
public static class AuthorizationSetup
{
    public static void Configure(WebApplicationBuilder builder)
    {
        builder.Services.AddAuthorization(options =>
        {
            options.FallbackPolicy = new AuthorizationPolicyBuilder()
                .RequireAuthenticatedUser()
                .Build();

            // Function-level policy: only admins may reach admin endpoints.
            options.AddPolicy("RequireAdmin", p => p.RequireRole("Admin"));

            // Resource-level policy: evaluated per document instance.
            options.AddPolicy("DocumentOwner", p =>
                p.Requirements.Add(new SameOwnerRequirement()));
        });

        builder.Services.AddSingleton<IAuthorizationHandler, DocumentOwnerHandler>();
    }
}

// ---------------------------------------------------------------------------
// 2. Resource-based authorization: role checks alone cannot prevent IDOR.
//    The handler compares the *resource's* owner to the *authenticated* user.
// ---------------------------------------------------------------------------
public sealed class SameOwnerRequirement : IAuthorizationRequirement;

public sealed record Document(int Id, string OwnerId, string Title, string Body);

public sealed class DocumentOwnerHandler
    : AuthorizationHandler<SameOwnerRequirement, Document>
{
    protected override Task HandleRequirementAsync(
        AuthorizationHandlerContext context,
        SameOwnerRequirement requirement,
        Document resource)
    {
        // The principal comes from the validated auth token — never from
        // a client-supplied field.
        var userId = context.User.FindFirstValue(ClaimTypes.NameIdentifier);

        if (userId is not null && userId == resource.OwnerId)
        {
            context.Succeed(requirement);
        }
        // No context.Fail(): absence of Succeed already denies (fail closed),
        // and other handlers (e.g. an admin-override handler) may still grant.
        return Task.CompletedTask;
    }
}

[ApiController]
[Route("api/documents")]
public sealed class DocumentsController(
    AppDbContext db,
    IAuthorizationService authz) : ControllerBase
{
    // VULNERABLE pattern (for contrast — do not ship):
    //   var doc = await db.Documents.FindAsync(id);
    //   return Ok(doc);            // any authenticated user reads any doc
    [HttpGet("{id:int}")]
    public async Task<IActionResult> Get(int id)
    {
        var doc = await db.Documents.FindAsync(id);
        if (doc is null) return NotFound();

        var result = await authz.AuthorizeAsync(User, doc, "DocumentOwner");
        // Return 404, not 403, so the endpoint does not confirm that the
        // resource exists to users who cannot access it.
        return result.Succeeded ? Ok(doc) : NotFound();
    }

    // -----------------------------------------------------------------------
    // 3. Ownership-scoped query: the cheapest anti-IDOR control. The WHERE
    //    clause makes it impossible to load another user's rows at all.
    // -----------------------------------------------------------------------
    [HttpGet]
    public async Task<IActionResult> ListMine()
    {
        var userId = User.FindFirstValue(ClaimTypes.NameIdentifier)!;

        var docs = await db.Documents
            .Where(d => d.OwnerId == userId) // scope by token identity
            .Select(d => new { d.Id, d.Title })
            .ToListAsync();

        return Ok(docs);
    }
}

public sealed class AppDbContext(DbContextOptions<AppDbContext> options)
    : DbContext(options)
{
    public DbSet<Document> Documents => Set<Document>();
}
