#!/usr/bin/env bash

# Check for python / python3
if command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_CMD="python"
else
    echo "[!] Python 3 is not installed or not in PATH."
    exit 1
fi

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "[Setup] Creating virtual environment (.venv)..."
    $PYTHON_CMD -m venv .venv
    if [ $? -ne 0 ]; then
        echo "[Error] Failed to create virtual environment."
        exit 1
    fi
    echo "[Setup] Installing dependencies (pymobiledevice3)..."
    .venv/bin/pip install -r requirements.txt
    if [ $? -ne 0 ]; then
        echo "[Error] Failed to install dependencies."
        exit 1
    fi
fi

# Run orchestrator
.venv/bin/python -u -m ios_capture.orchestrator "$@"
