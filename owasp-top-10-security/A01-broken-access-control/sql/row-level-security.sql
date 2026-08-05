-- A01:2025 Broken Access Control — SQL Server Row-Level Security (RLS)
--
-- Defense-in-depth: even if application-layer authorization is bypassed or a
-- service credential leaks, the database itself refuses to return rows that
-- don't belong to the current tenant/user context.

-------------------------------------------------------------------------------
-- 1. The app sets the acting tenant per connection, immediately after opening
--    it. SESSION_CONTEXT is a server-side key/value store scoped to the
--    session; @read_only = 1 prevents later code (or injected SQL) from
--    overwriting it for the lifetime of the session.
-------------------------------------------------------------------------------
-- Executed by the data access layer on connection open:
-- EXEC sys.sp_set_session_context @key = N'TenantId', @value = @tenantId, @read_only = 1;

-------------------------------------------------------------------------------
-- 2. Predicate function: returns a row iff the row's TenantId matches the
--    session's TenantId. Schemabound and inlineable, so the optimizer folds
--    it into query plans.
-------------------------------------------------------------------------------
CREATE SCHEMA Security;
GO

CREATE FUNCTION Security.fn_TenantPredicate (@TenantId INT)
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN
    SELECT 1 AS AccessGranted
    WHERE @TenantId = CAST(SESSION_CONTEXT(N'TenantId') AS INT);
GO

-------------------------------------------------------------------------------
-- 3. Bind the predicate to the table.
--    FILTER  = silently filters SELECT/UPDATE/DELETE to visible rows.
--    BLOCK   = rejects INSERT/UPDATE that would create rows outside the
--              caller's tenant (prevents cross-tenant writes, not just reads).
-------------------------------------------------------------------------------
CREATE SECURITY POLICY Security.TenantIsolationPolicy
    ADD FILTER PREDICATE Security.fn_TenantPredicate(TenantId) ON dbo.Invoices,
    ADD BLOCK  PREDICATE Security.fn_TenantPredicate(TenantId) ON dbo.Invoices AFTER INSERT,
    ADD BLOCK  PREDICATE Security.fn_TenantPredicate(TenantId) ON dbo.Invoices AFTER UPDATE
WITH (STATE = ON);
GO

-------------------------------------------------------------------------------
-- 4. Least privilege for the application login: the app account gets DML on
--    application tables only — no ALTER, no ability to disable the policy,
--    no server-level rights. A compromised app cannot switch RLS off.
-------------------------------------------------------------------------------
CREATE ROLE app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.Invoices TO app_rw;
DENY ALTER ANY SECURITY POLICY TO app_rw;
ALTER ROLE app_rw ADD MEMBER app_service_user;
GO

-- Verify as the app principal:
-- EXECUTE AS USER = 'app_service_user';
-- EXEC sys.sp_set_session_context @key = N'TenantId', @value = 42, @read_only = 1;
-- SELECT * FROM dbo.Invoices;   -- only tenant 42's rows
-- REVERT;
