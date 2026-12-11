# Production Readiness Checklist – AI Workforce Hub

- [ ] Replace `SECRET_KEY` and `CREDENTIAL_ENCRYPTION_KEY` in `.env` with cryptographically random secrets.
- [ ] Configure `BOOTSTRAP_ADMIN_PASSWORD` and rotate the `admin` account password immediately after initial login.
- [ ] Point `DATABASE_URL` to Microsoft SQL Server (`AIWorkforceHub`) and apply `database/schema/001_initial_schema.sql`, `database/stored_procedures/001_procedures.sql`, and `alembic upgrade head`.
- [ ] Restrict `ALLOWED_ORIGINS` to your production HTTPS origin.
- [ ] Configure TLS/HTTPS reverse proxy (IIS, Nginx, or Caddy) and Windows Firewall rules.
- [ ] Configure `N8N_WEBHOOK_SECRET` if using self-hosted n8n workflows (`workflows/n8n/`).
- [ ] Verify automated backup schedule using `deployment/windows/backup_database.ps1`.
- [ ] Confirm `ENABLE_PRODUCTION_DB_WRITES=false` until staging validation and human approval workflows are verified.
- [ ] Confirm `deployment/windows/health_check.ps1` returns HTTP 200 on `/api/v1/health` and `/api/v1/ready`.
