@echo off
REM ================================================================
REM  SuperAI one-time installer  (run from D:\SuperAI)
REM  - installs Python + Ollama if missing
REM  - keeps ALL AI models on D:\SuperAI\models (yours forever)
REM  - downloads brain, eyes, memory models
REM ================================================================
setlocal
cd /d "%~dp0"
title SuperAI installer

echo.
echo [1/6] Checking Python 3.12 (AI packages do not support Python 3.13/3.14 yet)...
set "PYEXE="
call :findpy
if not defined PYEXE (
    echo    Python 3.12 not found - installing it with winget ^(your other Python stays^)...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    call :findpy
)
if not defined PYEXE (
    echo.
    echo  Could not find Python 3.12. Install it from https://www.python.org/downloads/release/python-3129/
    echo  then run install.bat again.
    pause
    exit /b
)
echo    Using: %PYEXE%

echo [2/6] Creating private Python environment (.venv)...
REM remove an old .venv made with the wrong Python version
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)"
    if errorlevel 1 (
        echo    Old environment uses another Python version - rebuilding it...
        rmdir /s /q .venv
    )
)
if not exist ".venv\Scripts\python.exe" "%PYEXE%" -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo  Package install failed - copy the error above and send it to Claude.
    pause
    exit /b
)

echo [3/6] Storing AI models on D: drive...
set "MODELDIR=%~dp0models"
REM reuse your existing model folder so nothing downloads twice
if exist "D:\OllamaModels" set "MODELDIR=D:\OllamaModels"
if not exist "%MODELDIR%" mkdir "%MODELDIR%"
echo    Models folder: %MODELDIR%
setx OLLAMA_MODELS "%MODELDIR%" >nul
set "OLLAMA_MODELS=%MODELDIR%"
setx OLLAMA_MAX_LOADED_MODELS 2 >nul
setx OLLAMA_FLASH_ATTENTION 1 >nul
setx OLLAMA_KV_CACHE_TYPE q8_0 >nul

echo [4/6] Checking Ollama (local AI engine, uses your RTX GPU)...
where ollama >nul 2>nul
if errorlevel 1 (
    winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama"
)
REM keep a copy of the installer on D: so it works even if the website changes
if not exist "%~dp0installers" mkdir "%~dp0installers"
if not exist "%~dp0installers\OllamaSetup.exe" (
    powershell -NoProfile -Command "try { Invoke-WebRequest https://ollama.com/download/OllamaSetup.exe -OutFile '%~dp0installers\OllamaSetup.exe' } catch {}"
)

REM restart Ollama so it uses the D: model folder
taskkill /f /im "ollama app.exe" >nul 2>nul
taskkill /f /im ollama.exe >nul 2>nul
start "" /min ollama serve
timeout /t 5 >nul

echo [5/6] Downloading AI models to %MODELDIR%  (about 25 GB, first time only)...
ollama pull qwen3:14b
ollama pull qwen3-vl:8b
ollama pull nomic-embed-text
echo.
set /p BIG=Also download gpt-oss:20b (stronger reasoning, 14 GB)? [y/N]:
if /i "%BIG%"=="y" ollama pull gpt-oss:20b

echo [6/6] Creating desktop shortcut...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\SuperAI.lnk'); $s.TargetPath='%~dp0run.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; if (Test-Path '%~dp0assets\icon.ico') {$s.IconLocation='%~dp0assets\icon.ico'}; $s.Save()"

echo.
echo ================================================================
echo  DONE!  Start SuperAI from the desktop shortcut or run.bat
echo  Optional: build_exe.bat makes a standalone SuperAI.exe
echo ================================================================
pause
exit /b

:findpy
for /f "delims=" %%i in ('py -3.12 -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYEXE if exist "C:\Program Files\Python312\python.exe" set "PYEXE=C:\Program Files\Python312\python.exe"
exit /b
