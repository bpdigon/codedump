-- A09:2025 Security Logging and Alerting Failures — SQL Server Audit.
-- Application logs show what the app did; SQL Audit shows what ANYONE did to
-- the data — including access that bypassed the application entirely
-- (stolen credentials, curious admins, injected ad-hoc queries).

-------------------------------------------------------------------------------
-- 1. Server audit: the destination. Write to a path the SQL service account
--    can only APPEND to via the audit mechanism; forward files to the SIEM.
--    ON_FAILURE = FAIL_OPERATION makes auditing fail-closed for audited
--    actions (nothing audited can happen unaudited).
-------------------------------------------------------------------------------
USE master;
CREATE SERVER AUDIT AppSecurityAudit
TO FILE (
    FILEPATH = '/var/opt/mssql/audit/',
    MAXSIZE = 256 MB,
    MAX_ROLLOVER_FILES = 64,
    RESERVE_DISK_SPACE = OFF
)
WITH (QUEUE_DELAY = 1000, ON_FAILURE = FAIL_OPERATION);

ALTER SERVER AUDIT AppSecurityAudit WITH (STATE = ON);
GO

-------------------------------------------------------------------------------
-- 2. Server-level spec: authentication and privilege changes.
-------------------------------------------------------------------------------
CREATE SERVER AUDIT SPECIFICATION AppServerAuditSpec
FOR SERVER AUDIT AppSecurityAudit
    ADD (FAILED_LOGIN_GROUP),                  -- brute force / stuffing at DB plane
    ADD (SUCCESSFUL_LOGIN_GROUP),              -- baseline for anomaly detection
    ADD (SERVER_ROLE_MEMBER_CHANGE_GROUP),     -- someone became sysadmin
    ADD (SERVER_PERMISSION_CHANGE_GROUP),
    ADD (AUDIT_CHANGE_GROUP)                   -- tampering with the audit itself
WITH (STATE = ON);
GO

-------------------------------------------------------------------------------
-- 3. Database-level spec: watch the crown jewels. Every read of the
--    credential and PII tables is recorded with principal, statement, and
--    client info — the app's service account generates known patterns;
--    anything else is an alert.
-------------------------------------------------------------------------------
USE AppDb;
CREATE DATABASE AUDIT SPECIFICATION AppDbAuditSpec
FOR SERVER AUDIT AppSecurityAudit
    ADD (SELECT, UPDATE, DELETE ON dbo.UserCredentials BY public),
    ADD (SELECT ON dbo.Customers BY public),               -- PII reads
    ADD (DATABASE_PERMISSION_CHANGE_GROUP),
    ADD (DATABASE_ROLE_MEMBER_CHANGE_GROUP),
    ADD (SCHEMA_OBJECT_CHANGE_GROUP)                        -- DDL against prod
WITH (STATE = ON);
GO

-------------------------------------------------------------------------------
-- 4. Query the audit (or better: ship to the SIEM and alert there).
-------------------------------------------------------------------------------
SELECT event_time, action_id, server_principal_name,
       database_name, object_name, statement, client_ip
FROM sys.fn_get_audit_file('/var/opt/mssql/audit/*', DEFAULT, DEFAULT)
WHERE object_name = 'UserCredentials'
  AND server_principal_name <> 'identity_service'   -- everything unexpected
ORDER BY event_time DESC;
GO

-- Alert candidates at the DB plane:
--   FAILED_LOGIN_GROUP burst from one address     -> credential attack on SQL itself
--   UserCredentials read by a human login          -> incident, full stop
--   AUDIT_CHANGE_GROUP events                      -> someone is covering tracks
--   SCHEMA_OBJECT_CHANGE_GROUP outside deploy window -> unauthorized DDL
