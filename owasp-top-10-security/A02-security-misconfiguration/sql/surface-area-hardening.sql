-- A02:2025 Security Misconfiguration — SQL Server surface-area reduction
-- Run against new instances as part of provisioning; keep in source control
-- so drift is reviewable.

-------------------------------------------------------------------------------
-- 1. Disable high-risk features that ship available-but-off (verify they stay
--    off) or that older environments left enabled.
-------------------------------------------------------------------------------
EXEC sp_configure 'show advanced options', 1;
RECONFIGURE;

EXEC sp_configure 'xp_cmdshell', 0;              -- OS command execution from T-SQL
EXEC sp_configure 'Ole Automation Procedures', 0;
EXEC sp_configure 'clr enabled', 0;              -- unless CLR is genuinely required
EXEC sp_configure 'remote access', 0;            -- legacy remote server RPC
EXEC sp_configure 'Database Mail XPs', 0;        -- enable only on instances that send mail
RECONFIGURE;

EXEC sp_configure 'show advanced options', 0;
RECONFIGURE;
GO

-------------------------------------------------------------------------------
-- 2. The application never connects as sa / sysadmin. Create a dedicated
--    login with only the rights the app needs, mapped to a contained role.
-------------------------------------------------------------------------------
-- Password comes from the deployment secret store, not this script.
CREATE LOGIN app_service WITH PASSWORD = '$(APP_SERVICE_PASSWORD)',
    CHECK_POLICY = ON, CHECK_EXPIRATION = OFF;

USE AppDb;
CREATE USER app_service_user FOR LOGIN app_service;

-- DML on the app schema only — no db_owner, no ddl_admin.
CREATE ROLE app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO app_rw;
ALTER ROLE app_rw ADD MEMBER app_service_user;

-- Explicitly deny what the app must never do, so an accidental broader
-- GRANT elsewhere cannot re-open it (DENY wins over GRANT).
DENY ALTER, CONTROL ON SCHEMA::dbo TO app_rw;
DENY VIEW DEFINITION TO app_rw;   -- schema introspection is not needed at runtime
GO

-------------------------------------------------------------------------------
-- 3. Disable or rename what you don't use.
-------------------------------------------------------------------------------
ALTER LOGIN sa DISABLE;           -- use named sysadmin accounts with MFA'd access paths
-- Drop sample databases if present (AdventureWorks, Northwind) and any
-- orphaned users:  SELECT * FROM sys.database_principals WHERE type = 'S'
-- AND authentication_type = 0 AND name NOT IN ('guest','dbo','sys','INFORMATION_SCHEMA');

-------------------------------------------------------------------------------
-- 4. Encrypt the wire. Require TLS on the instance (certificate configured
--    via SQL Server Configuration Manager / registry), and set the client
--    connection string accordingly:
--      Encrypt=Mandatory;TrustServerCertificate=False
--    TrustServerCertificate=True in production is a misconfiguration: it
--    accepts any certificate and invites man-in-the-middle interception.
-------------------------------------------------------------------------------
