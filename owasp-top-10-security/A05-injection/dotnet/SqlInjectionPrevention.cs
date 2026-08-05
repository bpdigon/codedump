// A05:2025 Injection — SQL injection prevention across the three common .NET
// data-access styles. The rule everywhere: user input travels as a PARAMETER,
// never as SQL text.

using System.Data;
using Dapper;
using Microsoft.Data.SqlClient;
using Microsoft.EntityFrameworkCore;

namespace OwaspExamples.A05;

public sealed record ProductDto(int Id, string Name, decimal Price);

public sealed class ProductQueries(AppDbContext db, IDbConnection conn)
{
    // -----------------------------------------------------------------------
    // VULNERABLE — string concatenation builds attacker-controlled SQL.
    // searchTerm = "'; DROP TABLE Products; --" becomes executable code.
    // -----------------------------------------------------------------------
    // public Task<List<Product>> SearchBad(string searchTerm) =>
    //     db.Products
    //       .FromSqlRaw("SELECT * FROM Products WHERE Name LIKE '%" + searchTerm + "%'")
    //       .ToListAsync();

    // -----------------------------------------------------------------------
    // 1. EF Core LINQ — parameterized automatically. Preferred default.
    // -----------------------------------------------------------------------
    public Task<List<Product>> SearchLinq(string searchTerm) =>
        db.Products
          .Where(p => EF.Functions.Like(p.Name, $"%{Escape(searchTerm)}%"))
          .ToListAsync();

    // -----------------------------------------------------------------------
    // 2. EF Core raw SQL — FromSql (EF7+) / FromSqlInterpolated convert the
    //    interpolated holes into DbParameters. Same syntax as the vulnerable
    //    version, completely different semantics.
    // -----------------------------------------------------------------------
    public Task<List<Product>> SearchInterpolated(string searchTerm) =>
        db.Products
          .FromSql($"SELECT * FROM Products WHERE Name LIKE {"%" + Escape(searchTerm) + "%"}")
          .ToListAsync();

    // -----------------------------------------------------------------------
    // 3. Dapper — anonymous-object parameters map to @Named parameters.
    // -----------------------------------------------------------------------
    public Task<IEnumerable<ProductDto>> SearchDapper(string searchTerm) =>
        conn.QueryAsync<ProductDto>(
            "SELECT Id, Name, Price FROM Products WHERE Name LIKE @Pattern",
            new { Pattern = $"%{Escape(searchTerm)}%" });

    // -----------------------------------------------------------------------
    // 4. Raw ADO.NET — explicit SqlParameter with type and length. Typed
    //    parameters also avoid implicit-conversion plan-cache pollution.
    // -----------------------------------------------------------------------
    public async Task<ProductDto?> GetByName(string name, string connectionString)
    {
        await using var connection = new SqlConnection(connectionString);
        await using var cmd = new SqlCommand(
            "SELECT Id, Name, Price FROM Products WHERE Name = @Name", connection);
        cmd.Parameters.Add("@Name", SqlDbType.NVarChar, 200).Value = name;

        await connection.OpenAsync();
        await using var reader = await cmd.ExecuteReaderAsync();
        return await reader.ReadAsync()
            ? new ProductDto(reader.GetInt32(0), reader.GetString(1), reader.GetDecimal(2))
            : null;
    }

    // -----------------------------------------------------------------------
    // 5. Dynamic identifiers (ORDER BY, column selection) CANNOT be
    //    parameterized — SQL grammar forbids it. Allowlist-map the client
    //    token to a known identifier; reject anything else.
    // -----------------------------------------------------------------------
    private static readonly Dictionary<string, string> SortColumns =
        new(StringComparer.OrdinalIgnoreCase)
        {
            ["name"] = "Name",
            ["price"] = "Price",
        };

    public async Task<List<ProductDto>> ListSorted(string sortKey, bool desc)
    {
        if (!SortColumns.TryGetValue(sortKey, out var column))
            throw new ArgumentException("Unsupported sort key.", nameof(sortKey));

        // 'column' is now a server-chosen constant, safe to place in SQL text.
        var sql = $"SELECT Id, Name, Price FROM Products ORDER BY {column} {(desc ? "DESC" : "ASC")}";
        var rows = await conn.QueryAsync<ProductDto>(sql);
        return rows.ToList();
    }

    // LIKE wildcards are data-level injection: user input containing % or _
    // changes match semantics (and can be used for enumeration/DoS-y scans).
    private static string Escape(string term) =>
        term.Replace("[", "[[]").Replace("%", "[%]").Replace("_", "[_]");
}

public sealed class Product
{
    public int Id { get; set; }
    public required string Name { get; set; }
    public decimal Price { get; set; }
}

public sealed class AppDbContext(DbContextOptions<AppDbContext> o) : DbContext(o)
{
    public DbSet<Product> Products => Set<Product>();
}
