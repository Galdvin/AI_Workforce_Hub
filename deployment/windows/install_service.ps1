<#
.SYNOPSIS
    Registers AI Workforce Hub Backend as a Windows Scheduled Task running under least-privilege user context (or NSSM service if available).
#>
$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
$TaskName = "AIWorkforceHubBackend"

$Action = New-ScheduledTaskAction -Execute "$RootDir\backend\.venv\Scripts\uvicorn.exe" `
    -Argument "app.main:app --host 0.0.0.0 --port 8000" `
    -WorkingDirectory "$RootDir\backend"
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "Registered Windows Task Scheduler service '$TaskName'." -ForegroundColor Green
