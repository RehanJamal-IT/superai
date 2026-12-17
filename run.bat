@echo off
cd /d "%~dp0"
set "OLLAMA_MODELS=%~dp0models"
if exist "D:\OllamaModels" set "OLLAMA_MODELS=D:\OllamaModels"
REM start the local AI engine if it is not running
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min ollama serve
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
) else (
    echo Run install.bat first.
    pause
)
