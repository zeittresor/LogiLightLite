@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo .venv is missing. Run install_windows.bat first.
    pause
    exit /b 1
)
.venv\Scripts\python.exe app.py --cli
