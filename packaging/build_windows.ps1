# Builds DiskWise-Setup-<version>.exe on Windows.
# Needs: Python 3.12, Node 22, and Inno Setup 6 (winget install JRSoftware.InnoSetup  /  choco install innosetup).
# Run from anywhere:   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Version 1.0.0
param([string]$Version = "0.1.0")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step([string]$Label, [scriptblock]$Block) {
    Write-Host "==> $Label"
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit code $LASTEXITCODE)." }
}

function PyVersion([string]$exe) { & $exe -c "import sys; print(str(sys.version_info[0]) + '.' + str(sys.version_info[1]))" }

$sysPy = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $sysPy) { throw "Python 3.12 was not found on PATH. Install it from python.org and run again." }
$found = PyVersion $sysPy
if ($found -ne "3.12") { throw "Python 3.12 is required, but 'python' on PATH is $found ($sysPy). Install 3.12 or put it first on PATH." }

$py = Join-Path $root ".venv-build\Scripts\python.exe"
if ((Test-Path $py) -and ((PyVersion $py) -ne "3.12")) {
    Write-Host "==> Removing .venv-build (it was made with a different Python version)"
    Remove-Item -Recurse -Force (Join-Path $root ".venv-build")
}
if (-not (Test-Path $py)) { Step "Creating build environment" { python -m venv .venv-build } }
Step "Upgrading pip" { & $py -m pip install --upgrade pip }
Step "Installing pinned dependencies (PyTorch is large; first run takes a while)" { & $py -m pip install -r requirements-prod.txt }
Step "Installing the window component and PyInstaller" { & $py -m pip install -r desktop\requirements-desktop.txt pyinstaller }

Push-Location frontend
Step "Installing interface packages" { npm ci }
Step "Building the interface" { npm run build:app }
Pop-Location

Step "Bundling the app with PyInstaller" { & $py -m PyInstaller packaging\diskwise.spec --noconfirm --clean --workpath packaging\build --distpath packaging\dist }

$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
if (-not (Test-Path $iscc)) { throw "Inno Setup 6 not found. Install it (winget install JRSoftware.InnoSetup) and run again." }
Step "Creating the installer" { & $iscc "/DAppVersion=$Version" packaging\installer.iss }

Write-Host ""
Write-Host "Done: packaging\Output\DiskWise-Setup-$Version.exe"
