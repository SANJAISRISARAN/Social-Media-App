<#
.SYNOPSIS
    Start IntraSocial Streamlit Frontend on 0.0.0.0:8501 for local & LAN access.
#>
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$existing = Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Port 8501 is already in use (PID: $($existing[0].OwningProcess)). Skipping duplicate frontend start." -ForegroundColor Yellow
    exit 0
}

if (-not $env:API_BASE_URL) {
    $env:API_BASE_URL = "http://127.0.0.1:8000"
}

Write-Host "Starting IntraSocial Streamlit Frontend on http://0.0.0.0:8501 ..." -ForegroundColor Cyan
python -m streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true

