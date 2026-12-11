$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location "$RootDir\backend"

Write-Host "Running database schema initialization & Alembic migrations..." -ForegroundColor Cyan
$env:PYTHONPATH = "."
if (Get-Command sqlcmd -ErrorAction SilentlyContinue) {
    Write-Host "sqlcmd detected. Ensure DATABASE_URL in .env points to SQL Server if deploying to MSSQL." -ForegroundColor Yellow
}
.\.venv\Scripts\alembic.exe -c alembic.ini upgrade head
.\.venv\Scripts\python.exe -c "from app.main import init_app_state; init_app_state()"
Write-Host "Database initialized and seeded." -ForegroundColor Green
