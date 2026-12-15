@echo off
rem Starts DiskWise AI without a console window. Uses the project's virtual environment when there is one.
cd /d "%~dp0.."
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" "desktop\diskwise_desktop.py" %*
) else (
  start "" pythonw "desktop\diskwise_desktop.py" %*
)
