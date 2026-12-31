# Install Partha on Windows. Usage: .\scripts\install.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
py -m pip install --user .
Write-Host "Partha installed. Try: partha examples\hello.partha"
Write-Host "No-install option: open playground\playground.partha in any browser."
