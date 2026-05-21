@echo off
title iOS Capture - Live Sync

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo [Error] Python 3 is not installed or not in your system PATH.
    echo Please install Python 3 and try again.
    pause
    exit /b 1
)

:: Create virtual environment if it doesn't exist
if exist .venv goto :run
echo [Setup] Creating virtual environment (.venv)...
python -m venv .venv
if errorlevel 1 (
    echo [Error] Failed to create virtual environment.
    pause
    exit /b 1
)

echo [Setup] Installing dependencies (pymobiledevice3)...
.venv\Scripts\pip.exe install -r requirements.txt
if errorlevel 1 (
    echo [Error] Failed to install dependencies.
    pause
    exit /b 1
)

:run
:: Run orchestrator
.venv\Scripts\python.exe -u -m ios_capture.orchestrator %*
if errorlevel 1 (
    pause
    exit /b 1
)
