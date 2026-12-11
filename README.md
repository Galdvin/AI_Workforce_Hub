# AI Workforce Hub – Intelligent Data & Scraper Operations Platform

Enterprise centralized AI operations command center for registering, executing, monitoring, and governing specialized autonomous AI agents.

## Included Agents

1. **Data Cleaning & Validation Agent (`agent-data-cleaning`)**: Multi-source data ingestion (Excel, CSV, TSV, TXT, JSON, XML, SQL Server, REST API, local/network folders), data profiling, deterministic text/numeric/date/URL/null cleaning, configurable validation rule engine + hotel/OTA templates, duplicate detection (exact + RapidFuzz + geo proximity), quality scoring, AI-assisted semantic cleaning with caching/circuit-breaker/budget guardrails, human review queue, and formula-injection-safe export.
2. **Scraper Monitoring Agent (`agent-scraper-monitoring`)**: Registry for Perl, Python, Playwright, Selenium, Scrapy, Node.js, PowerShell, Batch, and API extractors; process, heartbeat, file, database, and API monitoring; status state machine; deterministic regex error classification + AI root cause analysis; website structure fingerprinting; controlled retry & recovery policies with circuit breakers; incident deduplication with MTTD/MTTR; multi-channel notifications; and event-driven triggers to the Data Cleaning Agent.

## Quick Start (Development)

### Backend (Python 3.11+)
```powershell
py -3.11 -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### Frontend (Node 20+ / Vite + React + TypeScript)
```powershell
cd frontend
npm install
npm run dev
```

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) – System architecture, modules, data flow, and extensibility.
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) – Phased execution plan.
- [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) – Live build status, test results, and milestones.
- [SECURITY.md](SECURITY.md) – Security controls, RBAC, prompt injection defense, and credential handling.
- [docs/](docs/) – User manual, developer manual, troubleshooting, benchmarks, and production checklist.
# AI_Workforce_Hub
