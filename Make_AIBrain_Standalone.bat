@echo off
cd /d "%~dp0"
echo ================================================================
echo  Make aibrain STANDALONE (built from your own weights file)
echo ================================================================
echo  Keep Ollama (or SuperAI) running. Needs about 10 GB free on the drive Ollama uses.
echo  Your current aibrain is replaced ONLY if the new one passes a test.
echo.
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% aibrain\make_standalone.py
echo.
pause
