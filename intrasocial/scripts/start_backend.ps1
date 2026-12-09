<#
.SYNOPSIS
    Start IntraSocial FastAPI Backend on 0.0.0.0:8000 for local & LAN access.
#>
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$existing = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Port 8000 is already in use (PID: $($existing[0].OwningProcess)). Skipping duplicate backend start." -ForegroundColor Yellow
    exit 0
}

Write-Host "Starting IntraSocial FastAPI Backend on http://0.0.0.0:8000 ..." -ForegroundColor Cyan
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

