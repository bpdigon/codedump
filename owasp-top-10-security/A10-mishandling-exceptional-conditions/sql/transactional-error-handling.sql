-- A10:2025 Mishandling of Exceptional Conditions — T-SQL error handling.
-- The database's version of "fail closed" is: an error anywhere in a unit of
-- work rolls back the WHOLE unit. Partial writes are the data-layer
-- equivalent of a skipped security check.

-------------------------------------------------------------------------------
-- The core pattern: SET XACT_ABORT ON + TRY/CATCH + THROW.
--
-- Why XACT_ABORT matters: without it, several classes of runtime error abort
-- only the STATEMENT and continue the batch with the transaction still open —
-- half your writes committed, half missing. With it, any runtime error dooms
-- the transaction. (It also guarantees rollback on client timeout, which
-- TRY/CATCH alone does NOT catch — the batch just stops executing.)
-------------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.TransferFunds
    @FromAccountId INT,
    @ToAccountId   INT,
    @Amount        DECIMAL(18,2)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;   -- non-negotiable in write procedures

    IF @Amount <= 0
        THROW 50010, 'Transfer amount must be positive.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        UPDATE dbo.Accounts
        SET Balance = Balance - @Amount
        WHERE AccountId = @FromAccountId
          AND Balance >= @Amount;          -- business invariant in the WHERE

        IF @@ROWCOUNT = 0
            THROW 50011, 'Insufficient funds or unknown source account.', 1;

        UPDATE dbo.Accounts
        SET Balance = Balance + @Amount
        WHERE AccountId = @ToAccountId;

        IF @@ROWCOUNT = 0
            THROW 50012, 'Unknown destination account.', 1;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;         -- nothing happened, atomically

        -- Re-raise the ORIGINAL error (number, severity, line) for the
        -- caller/log. THROW preserves it; legacy RAISERROR loses fidelity.
        THROW;
    END CATCH;
END;
GO

-------------------------------------------------------------------------------
-- Belt-and-braces: schema constraints make the invalid state impossible even
-- if a future code path forgets its checks (design invariants, see A06).
-------------------------------------------------------------------------------
ALTER TABLE dbo.Accounts WITH CHECK
    ADD CONSTRAINT CK_Accounts_NonNegativeBalance CHECK (Balance >= 0);
GO

-------------------------------------------------------------------------------
-- Error-message hygiene: raw SQL errors leak schema (table/column names,
-- constraint names encode business rules). The app layer catches SqlException,
-- logs the full detail with a correlation ID (A09), and returns a generic
-- ProblemDetails (A10 GlobalExceptionHandling.cs). Constraint-violation
-- numbers worth mapping to friendly, non-leaky messages app-side:
--   547  = CHECK/FK violation
--   2601/2627 = duplicate key
--   1205 = deadlock victim (retryable — with bounded, jittered retries)
-------------------------------------------------------------------------------
