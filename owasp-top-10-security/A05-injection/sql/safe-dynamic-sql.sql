-- A05:2025 Injection — safe dynamic SQL inside SQL Server itself.
-- Sometimes SQL must be assembled in T-SQL (report builders, admin tooling).
-- The same two rules apply as in application code:
--   values  -> parameters (sp_executesql)
--   identifiers -> allowlist + QUOTENAME

-------------------------------------------------------------------------------
-- VULNERABLE: EXEC of concatenated text. @SearchTerm = ''';DROP TABLE...--'
-- executes attacker SQL with the proc's privileges.
-------------------------------------------------------------------------------
-- CREATE PROCEDURE dbo.SearchProducts_Bad @SearchTerm NVARCHAR(200) AS
--     EXEC('SELECT * FROM dbo.Products WHERE Name LIKE ''%' + @SearchTerm + '%''');

-------------------------------------------------------------------------------
-- SAFE: sp_executesql with a typed parameter. The value never becomes SQL
-- text; plans are cached and reused as a bonus.
-------------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.SearchProducts
    @SearchTerm NVARCHAR(200)
AS
BEGIN
    SET NOCOUNT ON;

    -- Escape LIKE wildcards so user-supplied % / _ / [ are matched literally.
    DECLARE @Pattern NVARCHAR(220) = N'%' +
        REPLACE(REPLACE(REPLACE(@SearchTerm, N'[', N'[[]'), N'%', N'[%]'), N'_', N'[_]') + N'%';

    DECLARE @Sql NVARCHAR(MAX) = N'
        SELECT Id, Name, Price
        FROM dbo.Products
        WHERE Name LIKE @Pattern;';

    EXEC sys.sp_executesql
        @Sql,
        N'@Pattern NVARCHAR(220)',
        @Pattern = @Pattern;
END;
GO

-------------------------------------------------------------------------------
-- Dynamic identifiers: validate against catalog metadata, then QUOTENAME.
-- QUOTENAME brackets the identifier ([Name]) and doubles embedded ]
-- characters, making identifier-position injection impossible.
-------------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.ListProductsSorted
    @SortColumn SYSNAME,
    @Descending BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    -- Allowlist: the column must actually exist on the target table.
    IF NOT EXISTS (
        SELECT 1 FROM sys.columns
        WHERE object_id = OBJECT_ID(N'dbo.Products')
          AND name = @SortColumn
          AND name IN (N'Name', N'Price', N'CreatedAt'))  -- business allowlist, not every column
    BEGIN
        THROW 50001, 'Unsupported sort column.', 1;
    END;

    DECLARE @Sql NVARCHAR(MAX) = N'
        SELECT Id, Name, Price
        FROM dbo.Products
        ORDER BY ' + QUOTENAME(@SortColumn) +
        CASE WHEN @Descending = 1 THEN N' DESC' ELSE N' ASC' END + N';';

    EXEC sys.sp_executesql @Sql;
END;
GO

-------------------------------------------------------------------------------
-- Containment: run application queries under a principal that CANNOT drop
-- tables even if injection succeeds (see A02 surface-area-hardening.sql).
-- EXECUTE AS on procedures can grant narrow elevated capability without
-- widening the app login itself:
--   CREATE PROCEDURE ... WITH EXECUTE AS OWNER
-- grants only what the proc does, keeping ad-hoc injected statements powerless.
-------------------------------------------------------------------------------
