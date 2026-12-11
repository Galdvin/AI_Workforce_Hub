<#
.SYNOPSIS
    Backs up the AIWorkforceHub SQL Server database (or local SQLite dev DB).
#>
param(
    [string]$ServerInstance = "localhost",
    [string]$Database = "AIWorkforceHub",
    [string]$BackupDir = "$PSScriptRoot\..\..\backups"
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"

if (Get-Command sqlcmd -ErrorAction SilentlyContinue) {
    $BakFile = Join-Path (Resolve-Path $BackupDir).Path "${Database}_${Stamp}.bak"
    sqlcmd -S $ServerInstance -E -Q "BACKUP DATABASE [$Database] TO DISK = N'$BakFile' WITH NOFORMAT, INIT, NAME = N'$Database-Full', SKIP, STATS = 10;"
    Write-Host "SQL Server backup saved to $BakFile" -ForegroundColor Green
} else {
    $DevDb = "$PSScriptRoot\..\..\storage\ai_workforce_hub_dev.db"
    if (Test-Path $DevDb) {
        $CopyPath = Join-Path $BackupDir "ai_workforce_hub_dev_${Stamp}.db"
        Copy-Item $DevDb $CopyPath
        Write-Host "SQLite dev backup saved to $CopyPath" -ForegroundColor Green
    } else {
        Write-Warning "Neither sqlcmd nor dev database found."
    }
}
