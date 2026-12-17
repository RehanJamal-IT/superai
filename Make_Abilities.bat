@echo off
cd /d "%~dp0"
echo ================================================================
echo  ONE BRAIN: everything inside aibrain (think + code + tools)
echo ================================================================
echo  Keep Ollama (or SuperAI) running. Rebuilds aibrain from qwen3:14b (already installed) + a small eyes helper.
echo  Nothing is deleted. Safe to run again.
echo.
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% aibrain\make_abilities.py
echo.
ollama list
echo.
pause
