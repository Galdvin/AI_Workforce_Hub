-- ============================================================================
-- AI Workforce Hub - Initial Seed Data (Roles, Agents, Default Settings)
-- Note: Default admin user should be initialized via backend/scripts/seed_db.py
-- with an environment-configured password.
-- ============================================================================
USE [AIWorkforceHub];
GO

MERGE dbo.Roles AS target
USING (VALUES
    (N'Super Administrator', N'Full unrestricted platform governance and security administration'),
    (N'Administrator', N'Platform configuration, agent management, and user administration'),
    (N'Developer', N'Scraper registration, validation rules, workflows, and RCA review'),
    (N'Data Analyst', N'Data profiling, cleaning jobs, exports, and quality reports'),
    (N'Operations User', N'Scraper monitoring, incident acknowledgement, and approved recovery'),
    (N'Reviewer', N'Human review queue approval and correction dictionary management'),
    (N'Read-only User', N'View dashboards, reports, and execution status only')
) AS source (RoleName, Description)
ON target.RoleName = source.RoleName
WHEN NOT MATCHED THEN
    INSERT (RoleName, Description, IsSystem) VALUES (source.RoleName, source.Description, 1);
GO

MERGE dbo.AgentMaster AS target
USING (VALUES
    (N'agent-data-cleaning', N'Data Cleaning & Validation Agent', N'data_cleaning', N'Multi-source profiling, deterministic & AI-assisted cleaning, rule validation, duplicate detection, and quality scoring.', N'1.0.0', N'Healthy', N'Idle'),
    (N'agent-scraper-monitoring', N'Scraper Monitoring Agent', N'scraper_monitoring', N'Continuous process, heartbeat, file, database, and API monitoring with deterministic error classification, AI RCA, and controlled recovery.', N'1.0.0', N'Healthy', N'Idle')
) AS source (AgentId, AgentName, AgentType, Description, Version, HealthStatus, ExecutionStatus)
ON target.AgentId = source.AgentId
WHEN NOT MATCHED THEN
    INSERT (AgentId, AgentName, AgentType, Description, Version, HealthStatus, ExecutionStatus, IsEnabled)
    VALUES (source.AgentId, source.AgentName, source.AgentType, source.Description, source.Version, source.HealthStatus, source.ExecutionStatus, 1);
GO

MERGE dbo.SystemSettings AS target
USING (VALUES
    (N'monitoring.interval_seconds', N'60', N'scraper', N'Default scraper monitoring interval in seconds', 0),
    (N'recovery.max_retries', N'3', N'scraper', N'Default maximum retry attempts for recoverable failures', 0),
    (N'cleaning.min_quality_score', N'95.0', N'cleaning', N'Default minimum quality score threshold (%) for publishing', 0),
    (N'cleaning.auto_safe_formatting', N'true', N'cleaning', N'Automatically apply deterministic safe formatting corrections', 0),
    (N'cleaning.preserve_original_data', N'true', N'cleaning', N'Preserve raw source records alongside cleaned output', 0),
    (N'cleaning.auto_fuzzy_merge', N'false', N'cleaning', N'Never auto-merge fuzzy duplicates by default', 0),
    (N'scraper.auto_restart', N'false', N'scraper', N'Require explicit per-scraper authorization for automatic restarts', 0),
    (N'database.production_writes_enabled', N'false', N'database', N'Disabled until explicitly authorized by administrator', 0),
    (N'ui.timezone', N'Asia/Kolkata', N'ui', N'Display timezone for frontend UI', 0),
    (N'ui.default_theme', N'dark', N'ui', N'Default UI theme (dark or light)', 0)
) AS source (SettingKey, SettingValue, Category, Description, IsSecret)
ON target.SettingKey = source.SettingKey
WHEN NOT MATCHED THEN
    INSERT (SettingKey, SettingValue, Category, Description, IsSecret)
    VALUES (source.SettingKey, source.SettingValue, source.Category, source.Description, source.IsSecret);
GO
