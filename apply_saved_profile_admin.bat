@echo off
setlocal
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment missing. Run install_windows.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py --cli --backend openrgb
pause
