<#
.SYNOPSIS
    Launch both IntraSocial backend and frontend in separate windows and print LAN/Hotspot URLs.
#>
$ErrorActionPreference = "Stop"
$ScriptDir = $PSScriptRoot

Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$ScriptDir\start_backend.ps1`""
Start-Sleep -Seconds 2
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$ScriptDir\start_frontend.ps1`""

$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object -ExpandProperty IPAddress -Unique

Write-Host "`nIntraSocial LAN Services Launched!" -ForegroundColor Green
Write-Host "Local URL : http://localhost:8501"
foreach ($ip in $ips) {
    Write-Host "LAN URL   : http://$ip`:8501" -ForegroundColor Cyan
}
Write-Host "`nIf teammates on your Wi-Fi / Mobile Hotspot cannot connect, run (as Admin):" -ForegroundColor Yellow
Write-Host 'New-NetFirewallRule -DisplayName "IntraSocial Frontend" -Direction Inbound -LocalPort 8501 -Protocol TCP -Action Allow'
Write-Host 'New-NetFirewallRule -DisplayName "IntraSocial Backend"  -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow'

