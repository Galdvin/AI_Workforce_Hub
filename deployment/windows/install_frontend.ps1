$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location "$RootDir\frontend"

Write-Host "Installing and building React frontend..." -ForegroundColor Cyan
npm install
npm run build
Write-Host "Frontend build complete (dist/)." -ForegroundColor Green
