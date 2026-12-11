$ErrorActionPreference = "Stop"
$TaskName = "AIWorkforceHubBackend"
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "Unregistered '$TaskName'." -ForegroundColor Yellow
