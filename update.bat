@echo off
cd /d "%~dp0"
title SuperAI update
echo Installing new packages for SuperAI...
call .venv\Scripts\activate.bat
pip install -r requirements.txt
echo.
echo Done. Start SuperAI again.
pause
