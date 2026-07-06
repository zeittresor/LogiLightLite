@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title LogiLightLite - OpenRGB fallback installer

set "NO_PAUSE=0"
if /I "%~1"=="--no-pause" set "NO_PAUSE=1"

where powershell >nul 2>nul
if errorlevel 1 (
    echo [ERROR] PowerShell was not found. Cannot download or extract OpenRGB automatically.
    echo         Download OpenRGB manually from https://openrgb.org/releases.html
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_openrgb_fallback.ps1"
set "ERR=%ERRORLEVEL%"

if not "%ERR%"=="0" (
    echo.
    echo [ERROR] OpenRGB fallback installation failed with exit code %ERR%.
    echo Manual fallback: download OpenRGB from https://openrgb.org/releases.html
    echo and place OpenRGB.exe or the extracted OpenRGB folder into:
    echo   %~dp0tools\OpenRGB
    if "%NO_PAUSE%"=="0" pause
    exit /b %ERR%
)

if "%NO_PAUSE%"=="0" pause
exit /b 0
