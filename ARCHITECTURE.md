# System Architecture – AI Workforce Hub

## 1. Architectural Overview

AI Workforce Hub follows a modular, layered clean architecture designed for enterprise Windows Server and containerized deployments:

```text
+-----------------------------------------------------------------------+
|                       React + TypeScript Command Center               |
|  (TanStack Query, Zustand, Recharts, TanStack Table, WebSocket/SSE)   |
+-----------------------------------+-----------------------------------+
                                    | HTTPS / REST (/api/v1) & WS (/ws)
+-----------------------------------v-----------------------------------+
|                         FastAPI API Gateway                           |
|  Auth/RBAC | Rate Limiting | Correlation ID | Security Headers | Docs |
+--+--------------+------------------+------------------+---------------+
   |              |                  |                  |
+--v------+  +----v-----+     +------v-------+   +------v---------------+
| Agent   |  | Job      |     | AI Provider  |   | Event Outbox &       |
| Registry|  | Scheduler|     | Gateway      |   | n8n Webhook Engine   |
+--+------+  +----+-----+     +------+-------+   +------+---------------+
   |              |                  |                  |
   +--------------+------------------+------------------+
                  |
   +--------------v-------------------------------------+
   |                Pluggable Agent Modules             |
   |  +----------------------------------------------+  |
   |  | BaseAgent Interface (status, health, metrics)|  |
   |  +----------------------+-----------------------+  |
   |                         |                          |
   |       +-----------------+-----------------+        |
   |       v                                   v        |
   |  [Data Cleaning &               [Scraper Monitoring|
   |   Validation Agent]              Agent]            |
   +-------+-----------------------------------+--------+
           |                                   |
+----------v-----------------------------------v--------+
|  Connectors | Profiling | Rules | psutil | Incident   |
|  RapidFuzz  | Lingua    | Cache | Logs   | Recovery   |
+----------+-----------------------------------+--------+
           |                                   |
+----------v-----------------------------------v--------+
|        Microsoft SQL Server (AIWorkforceHub)          |
|   SQLAlchemy 2.0 + Alembic + Stored Procedures + Pool |
+-------------------------------------------------------+
```

## 2. Core Components

1. **Agent Registry (`backend/app/agents/base/`)**: Common `BaseAgent` abstract contract defining `agent_id`, `name`, `agent_type`, `version`, `input_schema`, `output_schema`, `execute()`, `health_check()`, `retry_config`, and `ai_usage`. New agents register declaratively at startup.
2. **Authentication & RBAC (`backend/app/security/`)**: JWT access/refresh tokens, bcrypt/PBKDF2 password hashing, 7 enterprise roles (`Super Administrator`, `Administrator`, `Developer`, `Data Analyst`, `Operations User`, `Reviewer`, `Read-only User`), permission checks on every endpoint, and immutable audit logging.
3. **AI Provider Gateway (`backend/app/ai_providers/`)**: Provider-independent adapter supporting OpenAI, Anthropic Claude, Google Gemini, Ollama, and OpenAI-compatible endpoints. Includes SHA-256 cache key deduplication, daily/monthly budget enforcement, rate limiting, PII/credential redaction, circuit breaker, and strict JSON schema validation.
4. **Data Cleaning & Validation Agent (`backend/app/agents/data_cleaning/`)**:
   - **Connectors**: CSV, TSV, TXT, XLSX, XLS, JSON, XML, SQL Server (read-only), REST API, local/network folders.
   - **Profiling**: Record counts, types, nulls, empties, unique/duplicates, language distribution (Lingua), min/max, patterns, candidate keys.
   - **Deterministic Cleaning**: Text normalization, HTML stripping/entity decoding, encoding repair, numeric/currency parsing, date validation, URL/email/phone/postal validation, configurable null placeholders.
   - **Rule Engine**: 19 rule types, 4 severity levels, 7 actions, versioning, hotel/OTA templates, no arbitrary code execution.
   - **Duplicate Detection**: Exact, normalized, composite-key, RapidFuzz fuzzy similarity, geographic Haversine proximity.
   - **Quality Scoring**: Weighted completeness (25%), validity (25%), consistency (20%), uniqueness (15%), language/format (15%) with critical-failure publishing gate.
   - **Review Queue & Export**: Human-in-the-loop approval, reusable correction dictionary, Excel formula-injection protection.
5. **Scraper Monitoring Agent (`backend/app/agents/scraper_monitoring/`)**:
   - **Registry**: Allowlisted executables/arguments, schedules, expected durations/record bounds, restart permission flags.
   - **Monitoring Engine**: `psutil` process inspection, heartbeat receiver API, output file freshness/schema checks, read-only SQL Server destination checks, API health checks.
   - **Status & Error Classification**: 14-state machine preventing false failures outside schedules; 38+ deterministic error categories + admin regex rules (with timeout guards).
   - **AI RCA & Structure Fingerprinting**: Sanitized log analysis distinguishing observed facts vs inferred causes; HTML/JSON structural diffing ignoring dynamic selectors.
   - **Recovery & Incidents**: Job locking, exponential backoff + jitter, circuit breaker, deduplicated incidents with MTTD/MTTR, multi-channel notifications.
6. **Event Outbox & Agent-to-Agent Communication (`backend/app/events/`)**: Durable `EventOutbox` table with idempotency keys (`scraper.completed` -> `data.ready` -> Data Cleaning job trigger) and authenticated n8n webhooks.
7. **Database (`database/` & `backend/app/models/`)**: Normalized `AIWorkforceHub` SQL Server schema with stored procedures, indexes, UTC timestamps, optimistic concurrency (`version`), and Alembic migrations.

## 3. Timezone & Data Preservation Policy

- All database timestamps are stored in **UTC**.
- UI renders timestamps in **Asia/Kolkata** (configurable).
- Source files and production database tables are never overwritten by default; cleaned outputs route through staging, validation, review, and controlled publishing.
