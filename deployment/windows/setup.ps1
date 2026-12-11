<#
.SYNOPSIS
    Master setup script for AI Workforce Hub on Windows 10/11 / Windows Server.
#>
$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $RootDir

Write-Host "=== AI Workforce Hub - Windows Setup ===" -ForegroundColor Cyan
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Update SECRET_KEY, CREDENTIAL_ENCRYPTION_KEY, and DATABASE_URL before production use." -ForegroundColor Yellow
}

& "$PSScriptRoot\install_backend.ps1"
& "$PSScriptRoot\install_frontend.ps1"
& "$PSScriptRoot\initialize_database.ps1"

Write-Host "Setup complete! Run deployment\windows\start_application.ps1 to launch." -ForegroundColor Green
