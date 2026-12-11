@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python snapshot_estados.py
) else (
    py -3 snapshot_estados.py
)
pause
