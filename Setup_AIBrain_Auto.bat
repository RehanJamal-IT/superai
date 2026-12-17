@echo off
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
echo Setting up AIBrain (no questions asked). Ollama must be running.
%PY% aibrain\make_aibrain.py
%PY% aibrain\export_training_data.py
echo.
echo Finished. Restart SuperAI, then open the Brain Lab button to test it.
pause
