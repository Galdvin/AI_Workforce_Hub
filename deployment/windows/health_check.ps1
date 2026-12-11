$ErrorActionPreference = "Stop"
try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -TimeoutSec 5
    $ready  = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/ready" -TimeoutSec 5
    Write-Host "Health: $($health.status) | Ready: $($ready.status) | Agents: $($ready.registered_agents)" -ForegroundColor Green
    exit 0
} catch {
    Write-Error "Health check failed: $_"
    exit 1
}
