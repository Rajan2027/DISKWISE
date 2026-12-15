# One-time setup for the DiskWise desktop app (Windows PowerShell).
# Installs the Python and Node packages, builds the interface and puts a shortcut on your desktop.
# Run from anywhere:   powershell -ExecutionPolicy Bypass -File desktop\setup_desktop.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Invoke-Step([string]$Label, [scriptblock]$Block) {
    Write-Host "==> $Label"
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit code $LASTEXITCODE). See the messages above." }
}

if (-not (Test-Path ".venv\Scripts\python.exe")) { Invoke-Step "Creating the Python virtual environment" { python -m venv .venv } }
$py = Join-Path $root ".venv\Scripts\python.exe"
Invoke-Step "Installing Python packages (this can take several minutes the first time)" { & $py -m pip install -r requirements.txt }
Invoke-Step "Installing the desktop window component" { & $py -m pip install -r desktop\requirements-desktop.txt }

Push-Location (Join-Path $root "frontend")
Invoke-Step "Installing interface packages" { npm ci }
Invoke-Step "Building the interface" { npm run build:app }
Pop-Location

& (Join-Path $PSScriptRoot "create_shortcut.ps1")
Write-Host ""
Write-Host "Done. Double-click 'DiskWise' on your desktop. Your data is kept in $env:APPDATA\DiskWise"
