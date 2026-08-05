-- A07:2025 Authentication Failures — credential storage schema.
-- The database stores verification material (hashes), never passwords, and
-- keeps the bookkeeping needed for lockout and stuffing detection.

CREATE TABLE dbo.UserCredentials (
    UserId              UNIQUEIDENTIFIER NOT NULL
        CONSTRAINT PK_UserCredentials PRIMARY KEY
        CONSTRAINT DF_UserCredentials_Id DEFAULT NEWID(),

    Email               NVARCHAR(320) NOT NULL,
    -- Normalized (upper/invariant) copy for uniqueness + lookup, so
    -- User@x.com and user@x.com cannot be distinct accounts.
    NormalizedEmail     NVARCHAR(320) NOT NULL,
    CONSTRAINT UQ_UserCredentials_Email UNIQUE (NormalizedEmail),

    -- Self-describing KDF output (algorithm$iterations$salt$hash — see A04
    -- PasswordHashing.cs). NOT a plain SHA of the password; wide enough for
    -- future algorithm migration.
    PasswordHash        VARCHAR(500) NOT NULL,

    -- Lockout bookkeeping (mirrors ASP.NET Core Identity's columns).
    FailedAccessCount   INT NOT NULL CONSTRAINT DF_UC_Failed DEFAULT 0,
    LockoutEndUtc       DATETIME2(0) NULL,        -- NULL = not locked out

    -- Invalidate all outstanding sessions/tokens when this changes
    -- (password change, admin reset, detected compromise).
    SecurityStamp       UNIQUEIDENTIFIER NOT NULL CONSTRAINT DF_UC_Stamp DEFAULT NEWID(),

    TwoFactorEnabled    BIT NOT NULL CONSTRAINT DF_UC_2FA DEFAULT 0,
    EmailConfirmedUtc   DATETIME2(0) NULL,
    CreatedUtc          DATETIME2(0) NOT NULL CONSTRAINT DF_UC_Created DEFAULT SYSUTCDATETIME(),
    PasswordChangedUtc  DATETIME2(0) NOT NULL CONSTRAINT DF_UC_PwdChanged DEFAULT SYSUTCDATETIME()
);
GO

-- TOTP secrets / recovery codes are secrets, not verifiers: encrypt them
-- (application-layer AES-GCM per A04, or Always Encrypted) — hashing would
-- make TOTP verification impossible. Recovery codes CAN be hashed (they are
-- verified like passwords, single-use).
CREATE TABLE dbo.UserRecoveryCodes (
    UserId       UNIQUEIDENTIFIER NOT NULL
        CONSTRAINT FK_RecoveryCodes_User REFERENCES dbo.UserCredentials(UserId),
    CodeHash     VARCHAR(500) NOT NULL,     -- KDF-hashed, single use
    UsedUtc      DATETIME2(0) NULL,
    CONSTRAINT PK_UserRecoveryCodes PRIMARY KEY (UserId, CodeHash)
);
GO

-------------------------------------------------------------------------------
-- Least privilege: only the identity service's principal touches these
-- tables. The general application role gets nothing here — a SQL injection
-- in a product-search query must not be able to read password hashes.
-------------------------------------------------------------------------------
CREATE ROLE identity_service;
GRANT SELECT, INSERT, UPDATE ON dbo.UserCredentials TO identity_service;
GRANT SELECT, INSERT, UPDATE ON dbo.UserRecoveryCodes TO identity_service;

DENY SELECT, INSERT, UPDATE, DELETE ON dbo.UserCredentials TO app_rw;
DENY SELECT, INSERT, UPDATE, DELETE ON dbo.UserRecoveryCodes TO app_rw;
GO
