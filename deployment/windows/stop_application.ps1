$ErrorActionPreference = "Continue"
$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
$PidFile = "$RootDir\logs\pids.json"

if (Test-Path $PidFile) {
    $pids = Get-Content $PidFile | ConvertFrom-Json
    if ($pids.backend_pid) { Stop-Process -Id $pids.backend_pid -Force -ErrorAction SilentlyContinue }
    if ($pids.frontend_pid) { Stop-Process -Id $pids.frontend_pid -Force -ErrorAction SilentlyContinue }
    Remove-Item $PidFile -Force
    Write-Host "Stopped AI Workforce Hub processes." -ForegroundColor Yellow
} else {
    Write-Host "No pids.json found. Checking uvicorn/node processes..." -ForegroundColor Yellow
}
