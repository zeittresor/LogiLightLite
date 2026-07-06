@echo off
setlocal
cd /d "%~dp0"
title LogiLightLite Admin Launcher

echo Starting LogiLightLite with administrator rights ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~dp0run_windows.bat' -WorkingDirectory '%~dp0' -Verb RunAs"
exit /b 0
