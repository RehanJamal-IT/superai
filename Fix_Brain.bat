@echo off
cd /d "%~dp0"
echo ================================================================
echo  SuperAI Brain Repair - builds aibrain, aibrain-fast, think, code, vision
echo  1. CLOSE SuperAI now.   2. Keep this window open until it says DONE.
echo  Downloads are large (about 25 GB in total). Nothing is deleted.
echo ================================================================
pause
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% Fix_Brain.py
echo.
pause
