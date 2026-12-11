-- ============================================================================
-- AI Workforce Hub - SQL Server Stored Procedures
-- ============================================================================
USE [AIWorkforceHub];
GO

CREATE OR ALTER PROCEDURE dbo.sp_GetDashboardSummary
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        (SELECT COUNT(*) FROM dbo.AgentMaster) AS TotalAgents,
        (SELECT COUNT(*) FROM dbo.AgentMaster WHERE IsEnabled = 1) AS ActiveAgents,
        (SELECT COUNT(*) FROM dbo.ScraperMaster) AS TotalScrapers,
        (SELECT COUNT(*) FROM dbo.ScraperMaster WHERE CurrentStatus = 'Running') AS RunningScrapers,
        (SELECT COUNT(*) FROM dbo.ScraperMaster WHERE CurrentStatus = 'Healthy') AS HealthyScrapers,
        (SELECT COUNT(*) FROM dbo.ScraperMaster WHERE CurrentStatus = 'Failed') AS FailedScrapers,
        (SELECT COUNT(*) FROM dbo.ScraperMaster WHERE CurrentStatus = 'Warning') AS WarningScrapers,
        (SELECT ISNULL(SUM(ProcessedRecords), 0) FROM dbo.CleaningJobs) AS TotalProcessedRecords,
        (SELECT ISNULL(SUM(CorrectedRecords), 0) FROM dbo.CleaningJobs) AS CorrectedRecords,
        (SELECT ISNULL(SUM(RejectedRecords), 0) FROM dbo.CleaningJobs) AS RejectedRecords,
        (SELECT COUNT(*) FROM dbo.DataReviewQueue WHERE ReviewStatus = 'Pending') AS PendingReviewRecords,
        (SELECT ISNULL(AVG(FinalQualityScore), 0) FROM dbo.CleaningJobs WHERE FinalQualityScore IS NOT NULL) AS OverallQualityScore,
        (SELECT COUNT(*) FROM dbo.ScraperIncidents WHERE Status NOT IN ('Resolved', 'Closed')) AS OpenIncidents,
        (SELECT COUNT(*) FROM dbo.ScraperIncidents WHERE Severity = 'Critical' AND Status NOT IN ('Resolved', 'Closed')) AS CriticalIncidents,
        (SELECT COUNT(*) FROM dbo.ScraperRecoveryAttempts WHERE Outcome = 'Succeeded') AS SuccessfulRecoveries,
        (SELECT ISNULL(SUM(RequestCount), 0) FROM dbo.AIUsageMetrics) AS TotalAiRequests,
        (SELECT ISNULL(SUM(TotalTokens), 0) FROM dbo.AIUsageMetrics) AS TotalAiTokens,
        (SELECT ISNULL(SUM(EstimatedCostUsd), 0) FROM dbo.AIUsageMetrics) AS EstimatedAiCostUsd;
END
GO

CREATE OR ALTER PROCEDURE dbo.sp_UpsertScraperIncident
    @ScraperId UNIQUEIDENTIFIER,
    @ExecutionId UNIQUEIDENTIFIER = NULL,
    @Fingerprint NVARCHAR(128),
    @Title NVARCHAR(250),
    @Description NVARCHAR(MAX),
    @ErrorCategory NVARCHAR(80),
    @Severity NVARCHAR(30),
    @EvidenceJson NVARCHAR(MAX) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @ExistingIncidentId UNIQUEIDENTIFIER;

    SELECT TOP 1 @ExistingIncidentId = IncidentId
    FROM dbo.ScraperIncidents
    WHERE ScraperId = @ScraperId
      AND Fingerprint = @Fingerprint
      AND Status NOT IN ('Resolved', 'Closed');

    IF @ExistingIncidentId IS NOT NULL
    BEGIN
        UPDATE dbo.ScraperIncidents
        SET OccurrenceCount = OccurrenceCount + 1,
            LastOccurrenceAt = SYSUTCDATETIME(),
            ExecutionId = COALESCE(@ExecutionId, ExecutionId)
        WHERE IncidentId = @ExistingIncidentId;

        INSERT INTO dbo.IncidentOccurrences (IncidentId, ExecutionId, EvidenceExcerpt)
        VALUES (@ExistingIncidentId, @ExecutionId, LEFT(@Description, 2000));

        SELECT @ExistingIncidentId AS IncidentId, 1 AS Deduplicated;
    END
    ELSE
    BEGIN
        DECLARE @NewId UNIQUEIDENTIFIER = NEWSEQUENTIALID();
        INSERT INTO dbo.ScraperIncidents (
            IncidentId, ScraperId, ExecutionId, Fingerprint, Title, Description,
            ErrorCategory, Severity, Status, SupportingEvidenceJson
        )
        VALUES (
            @NewId, @ScraperId, @ExecutionId, @Fingerprint, @Title, @Description,
            @ErrorCategory, @Severity, 'Open', @EvidenceJson
        );

        INSERT INTO dbo.IncidentOccurrences (IncidentId, ExecutionId, EvidenceExcerpt)
        VALUES (@NewId, @ExecutionId, LEFT(@Description, 2000));

        SELECT @NewId AS IncidentId, 0 AS Deduplicated;
    END
END
GO

CREATE OR ALTER PROCEDURE dbo.sp_PurgeExpiredRetentionData
    @LogRetentionDays INT = 30,
    @CacheRetentionDays INT = 14
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @LogCutoff DATETIME2 = DATEADD(DAY, -@LogRetentionDays, SYSUTCDATETIME());
    DECLARE @CacheCutoff DATETIME2 = DATEADD(DAY, -@CacheRetentionDays, SYSUTCDATETIME());

    DELETE FROM dbo.ScraperLogs WHERE LoggedAt < @LogCutoff;
    DELETE FROM dbo.SystemHealthLogs WHERE RecordedAt < @LogCutoff;
    DELETE FROM dbo.AIResponseCache WHERE ExpiresAt IS NOT NULL AND ExpiresAt < SYSUTCDATETIME();
    DELETE FROM dbo.AIResponseCache WHERE ExpiresAt IS NULL AND CreatedAt < @CacheCutoff;
END
GO
