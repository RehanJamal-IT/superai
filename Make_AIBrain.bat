@echo off
cd /d "%~dp0"
echo ================================================================
echo  Make AIBrain - your own copy of the Qwen brain (same weights)
echo ================================================================
echo  Keep SuperAI or Ollama running. Nothing is deleted.
echo.
set /p COPY=Also copy the weights FILE into D:\SuperAI\aibrain\weights (about 9 GB)? (y/n): 
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
if /i "%COPY%"=="y" (%PY% aibrain\make_aibrain.py --copy-weights) else (%PY% aibrain\make_aibrain.py)
echo.
echo Saving your good conversations for future tuning...
%PY% aibrain\export_training_data.py
echo.
pause
