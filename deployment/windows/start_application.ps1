$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path

Write-Host "Starting AI Workforce Hub Backend & Frontend..." -ForegroundColor Cyan
$BackendCmd = "Set-Location '$RootDir\backend'; `$env:PYTHONPATH='.'; .\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000"
$FrontendCmd = "Set-Location '$RootDir\frontend'; npm run preview -- --host 0.0.0.0 --port 5173"

$bProc = Start-Process powershell -ArgumentList "-NoExit", "-Command", $BackendCmd -PassThru
$fProc = Start-Process powershell -ArgumentList "-NoExit", "-Command", $FrontendCmd -PassThru

@{ backend_pid = $bProc.Id; frontend_pid = $fProc.Id } | ConvertTo-Json | Set-Content "$RootDir\logs\pids.json"
Write-Host "Started! Backend PID=$($bProc.Id) on :8000 | Frontend PID=$($fProc.Id) on :5173" -ForegroundColor Green
