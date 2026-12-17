@echo off
REM Run the market widget from source (no build needed). Appears in the system tray near the clock.
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" market_widget.py
) else (
    echo Run install.bat first.
    pause
)
