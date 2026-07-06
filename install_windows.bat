@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title LogiLightLite Installer

echo ============================================================
echo  LogiLightLite 0.3.5 - Windows Installer
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found. Please install Python 3.10 or newer.
    pause
    exit /b 1
)

if not exist .venv (
    echo [1/4] Creating local Python environment .venv ...
    python -m venv .venv
    if errorlevel 1 goto fail
) else (
    echo [1/4] .venv already exists.
)

echo [2/4] Installing/updating Python dependencies ...
call .venv\Scripts\python.exe -m pip install --upgrade pip
call .venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo [3/4] Installing/updating OpenRGB backend ...
if exist "tools\OpenRGB\OpenRGB.exe" (
    echo OpenRGB backend already installed.
    > "openrgb_path.txt" echo %~dp0tools\OpenRGB\OpenRGB.exe
) else (
    call install_openrgb_fallback.bat --no-pause
    if errorlevel 1 (
        echo.
        echo [WARN] OpenRGB backend installation failed.
        echo        The app will still start, but the G203 LIGHTSYNC usually needs OpenRGB on Windows.
    )
)

echo [4/4] Starting app ...
call run_windows.bat
exit /b 0

:fail
echo.
echo [ERROR] Installation failed.
pause
exit /b 1
