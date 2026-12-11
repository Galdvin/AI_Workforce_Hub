# Developer Manual – AI Workforce Hub

## 1. Adding a New Autonomous Agent
1. Create a new package under `backend/app/agents/<new_agent>/`.
2. Subclass `BaseAgent` from `backend/app/agents/base/interface.py`:
   - Set unique `agent_id`, `agent_name`, `agent_type`, `version`.
   - Implement `input_schema()`, `output_schema()`, `health_check(db)`, and `async execute(context, db) -> AgentExecutionResult`.
3. Register the instance in `init_app_state()` in `backend/app/main.py` via `agent_registry.register(YourNewAgent())`.
4. At startup, `agent_registry.sync_to_database(db)` automatically registers the agent in `AgentMaster` and exposes it in `/api/v1/agents` and the AI Agent Center UI.

## 2. Database & Migrations
- Production SQL Server DDL: `database/schema/001_initial_schema.sql`
- Stored Procedures: `database/stored_procedures/001_procedures.sql`
- Alembic Migrations: `cd backend && .\.venv\Scripts\alembic.exe upgrade head`

## 3. Heartbeat Integration
- **Python**: Import `send_heartbeat` from `integrations/python/awh_heartbeat.py`.
- **Perl**: Use `AWHHeartbeat::send_heartbeat(...)` from `integrations/perl/AWHHeartbeat.pm`.
- **Remote Hosts**: Run `integrations/remote_worker/worker.py` on remote scraper servers.

## 4. Windows Prerequisites
1. Install Python 3.11+ (`py -3.11`), Node.js 20+, and Microsoft ODBC Driver 17/18 for SQL Server.
2. Run `deployment\windows\setup.ps1`.
3. Configure `.env` with `DATABASE_URL=mssql+pyodbc://...`, `SECRET_KEY`, and `CREDENTIAL_ENCRYPTION_KEY`.
4. Optionally configure HTTPS via IIS/Caddy reverse proxy and open Windows Firewall TCP port 443/8000 as required.
