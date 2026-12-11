# Troubleshooting Guide – AI Workforce Hub

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| `pyodbc` connection error | ODBC Driver version mismatch or SQL Server TCP/IP disabled | Verify installed driver via `Get-OdbcDriver` and match `driver=...` in `DATABASE_URL`. |
| `401 Unauthorized` on API | Expired JWT or mismatched `SECRET_KEY` across restarts | Set a persistent `SECRET_KEY` in `.env` and sign in again. |
| AI cleaning skipped | No AI provider enabled, daily budget reached, or circuit breaker open | Check **Administration → AI Provider Config** and `AIUsageMetrics`. Rule-based cleaning continues normally. |
| Scraper marked `Authentication Required` | HTTP 401 or expired session detected in logs | Renew scraper credentials/session manually and acknowledge/resolve the incident; auto-retry is intentionally blocked. |
| Scraper restart blocked (403) | `restart_allowed` is disabled by default | Enable `restart_allowed` on the specific scraper in **Scraper Registry** after verifying idempotency. |
| Excel upload rejected | Extension not in `ALLOWED_UPLOAD_EXTENSIONS` or size > `MAX_UPLOAD_SIZE_MB` | Convert to `.xlsx`/`.csv` or adjust `.env` limits. |
