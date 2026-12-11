# Development Plan – AI Workforce Hub

## Phase 1 – Architecture and Foundation
- Initialize Git repository, folder hierarchy, `.gitignore`, `.env.example`, and documentation (`ARCHITECTURE.md`, `SECURITY.md`, `DEVELOPMENT_PLAN.md`, `IMPLEMENTATION_STATUS.md`).
- Create full SQL Server T-SQL schema (`database/schema/`), stored procedures (`database/stored_procedures/`), and seed scripts (`database/seed/`).
- Set up Python 3.11 virtual environment, FastAPI app, SQLAlchemy models, Alembic migrations, structured JSON logging with correlation IDs, JWT + RBAC authentication, audit trail, and `BaseAgent` registry.
- Initialize React + TypeScript + Vite + Tailwind CSS frontend shell with collapsible sidebar, dark/light theme, WebSocket client, login flow, and real-time Main Dashboard.

## Phase 2 – Data Cleaning & Validation Agent
- Implement multi-source connectors (CSV, TSV, TXT, XLSX, XLS, JSON, XML, SQL Server read-only, REST API, folder connector).
- Implement Data Profiling Engine, Deterministic Rule-Based Cleaning (text, numeric, date, URL/contact, nulls), Configurable Validation Rule Engine + Hotel/OTA templates, Duplicate Detection (exact + RapidFuzz + Haversine), and Quality Scoring.
- Implement AI Provider Gateway (OpenAI, Anthropic, Gemini, Ollama, OpenAI-compatible) with cache, circuit breaker, PII redaction, and cost/token limits.
- Implement Review Queue, Correction Dictionary, and Export Engine (with Excel formula injection sanitization).
- Build Data Cleaning Dashboard, New Cleaning Job wizard, Profiling, Rules, Review Queue, Duplicate Management, Quality Reports, and Correction Dictionary pages.

## Phase 3 – Scraper Monitoring Agent
- Implement Scraper Registry with allowlisted execution policies and `psutil` process management.
- Implement Process, Heartbeat, File, Database, and API monitoring engines + 14-state status engine.
- Implement 38+ deterministic error classifiers, regex matcher, AI Root Cause Analysis, and Website Structure Fingerprinting.
- Implement Recovery & Retry engine (backoff, jitter, circuit breaker, job locks), Incident Management (deduplication, MTTD/MTTR), and Notification Engine.
- Build Scraper Monitoring Command Center, Registry, Live Logs, Incidents, Recovery History, and Performance Analytics pages.
- Provide Perl and Python heartbeat integration libraries + sample scrapers + realistic dirty datasets.

## Phase 4 – Agent Integration & Automation
- Implement `EventOutbox` reliable delivery and Scraper-to-Cleaning automatic pipeline (`scraper.completed` -> `data.ready` -> Cleaning Job).
- Create 6 importable n8n workflow JSONs (`workflows/n8n/`).
- Implement WebSocket live push updates for jobs, heartbeats, incidents, and notifications.
- Build Management Reports (Daily, Weekly, Monthly, Custom) and Export Center.

## Phase 5 – Production Preparation & Verification
- Create Windows PowerShell installation, service, backup, and health check scripts (`deployment/windows/`) and Docker setup (`deployment/docker/`).
- Run synthetic benchmarks (1k, 10k, 100k, 1M records) and document actual measured results.
- Execute unit, integration, security, and end-to-end automated tests.
- Finalize `docs/` manuals, `PRODUCTION_READINESS.md`, `CHANGELOG.md`, and `IMPLEMENTATION_STATUS.md`.
