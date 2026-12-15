# Creates "DiskWise" shortcuts on the desktop and in the Start menu. Needs the .venv made by setup_desktop.ps1.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) { throw "No .venv found. Run desktop\setup_desktop.ps1 first." }

$shell = New-Object -ComObject WScript.Shell
foreach ($folder in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    $old = Join-Path $folder "DiskWise AI.lnk"
    if (Test-Path $old) { Remove-Item $old; Write-Host "Removed the old shortcut: $old" }
    $link = Join-Path $folder "DiskWise.lnk"
    $sc = $shell.CreateShortcut($link)
    $sc.TargetPath = $pythonw
    $sc.Arguments = '"' + (Join-Path $root "desktop\diskwise_desktop.py") + '"'
    $sc.WorkingDirectory = $root
    $sc.IconLocation = (Join-Path $root "desktop\diskwise.ico")
    $sc.Description = "DiskWise - ALMA disk morphology workbench"
    $sc.Save()
    Write-Host "Shortcut created: $link"
}
