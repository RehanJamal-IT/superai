@echo off
REM ======================================================================
REM  Build the OFFLINE SuperAI installer  ->  D:\SuperAI_Installer\
REM  Run this on YOUR laptop (where SuperAI already works). The result
REM  (SuperAI-Setup.exe + SuperAI-Setup-*.bin) installs on any Windows 10/11
REM  x64 PC with NO internet and NO other software - like a Windows ISO.
REM  Includes: the app, its own Python, Ollama + AI models, DuckDB Excel
REM  support, the Urdu voices (Uzma online via edge-tts, eSpeak NG offline).
REM ======================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title Building SuperAI offline installer
set "PAYLOAD=%~dp0build_payload"

if not exist ".venv\Scripts\python.exe" (echo Run install.bat first. & pause & exit /b)
call .venv\Scripts\activate.bat

echo.
echo [1/7] Checking build tools...
pip install -q "pyinstaller>=6.6" "edge-tts>=6.1"
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo    Installing Inno Setup ^(only needed on THIS build PC^)...
    winget install -e --id JRSoftware.InnoSetup --accept-package-agreements --accept-source-agreements
    set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if not exist "!ISCC!" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
)
if not exist "%ISCC%" (echo Inno Setup not found - install it from jrsoftware.org and run again. & pause & exit /b)

if exist "%PAYLOAD%" rmdir /s /q "%PAYLOAD%"
mkdir "%PAYLOAD%"

echo.
echo [2/7] Freezing SuperAI into a standalone program (own Python inside)...
REM stop a running SuperAI and clear old build folders (locked files made the last build fail)
taskkill /f /im SuperAI.exe >nul 2>&1
if exist build\work rmdir /s /q build\work
if exist build\dist rmdir /s /q build\dist
if exist build\SuperAI.spec del /q build\SuperAI.spec
pyinstaller --noconfirm --clean --windowed --name SuperAI --icon "%~dp0assets\icon.ico" ^
  --distpath build\dist --workpath build\work --specpath build ^
  --add-data "%~dp0assets;assets" ^
  --collect-submodules tools --collect-submodules memory --collect-submodules vision ^
  --collect-submodules core --collect-submodules ui ^
  --collect-all rapidocr_onnxruntime --collect-all pywinauto --collect-all pyqtgraph ^
  --collect-all MetaTrader5 --collect-all duckdb --collect-all yfinance --collect-all edge_tts ^
  --collect-data trafilatura --collect-data justext --collect-data certifi --collect-data tzdata ^
  --hidden-import ddgs --hidden-import feedparser --hidden-import win32com.client --hidden-import pythoncom ^
  --hidden-import send2trash --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
  --hidden-import edge_tts ^
  --hidden-import tools.files --hidden-import tools.data --hidden-import tools.web --hidden-import tools.computer ^
  --hidden-import tools.system --hidden-import tools.email_tools --hidden-import tools.office ^
  --hidden-import tools.coding --hidden-import tools.market --hidden-import tools.market_pro --hidden-import tools.helpdesk --hidden-import tools.ticket_inbox --hidden-import tools.geo --hidden-import tools.inventory --hidden-import tools.monitor --hidden-import tools.checklists --hidden-import tools.cloud_backup --hidden-import ui.speaker --hidden-import PySide6.QtTextToSpeech --hidden-import ui.it_tabs --hidden-import tools.scripts --hidden-import tools.m365 --hidden-import tools.jobs --hidden-import tools.journal --hidden-import tools.backtest --hidden-import tools.notify --hidden-import tools.daily --hidden-import tools.phone_sync --hidden-import tools.telegram_bridge --hidden-import ui.it_window --hidden-import ui.career_window --hidden-import ui.history_window --hidden-import core.history --hidden-import tools.tutor --hidden-import memory.tools ^
  --hidden-import pypdf --hidden-import docx --hidden-import pptx --hidden-import cv2 ^
  --collect-data docx --collect-data pptx ^
  main.py
if errorlevel 1 (echo PyInstaller build FAILED. & pause & exit /b)
robocopy "build\dist\SuperAI" "%PAYLOAD%\app" /E /NFL /NDL /NJH /NJS >nul

echo.
echo [3/7] Self-test of the frozen program...
powershell -NoProfile -Command "$p = Start-Process -FilePath '%PAYLOAD%\app\SuperAI.exe' -ArgumentList '--run-script','%~dp0installer\selftest.py' -Wait -PassThru -RedirectStandardOutput '%~dp0build\selftest.txt' -RedirectStandardError '%~dp0build\selftest_err.txt'; exit $p.ExitCode"
set ST=%ERRORLEVEL%
type build\selftest.txt
type build\selftest_err.txt
python installer\helpers.py clean "%PAYLOAD%\app"
if not "%ST%"=="0" (echo SELF-TEST FAILED - send build\selftest*.txt to Claude. & pause & exit /b)

echo.
echo [4/7] Packing the AI engine (Ollama)...
set "OLL=%LOCALAPPDATA%\Programs\Ollama"
if exist "%OLL%\ollama.exe" (
    robocopy "%OLL%" "%PAYLOAD%\ollama" /E /XF "ollama app.exe" unins*.* *.log /NFL /NDL /NJH /NJS >nul
) else (
    echo    Downloading Ollama standalone package...
    powershell -NoProfile -Command "Invoke-WebRequest https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip -OutFile build\ollama.zip; Expand-Archive build\ollama.zip -DestinationPath '%PAYLOAD%\ollama' -Force"
)
if not exist "%PAYLOAD%\ollama\ollama.exe" (echo Could not pack Ollama. & pause & exit /b)

echo.
echo [5/7] Packing AI models...
set "SRCMODELS=%OLLAMA_MODELS%"
if "%SRCMODELS%"=="" if exist "D:\OllamaModels" set "SRCMODELS=D:\OllamaModels"
if "%SRCMODELS%"=="" set "SRCMODELS=%USERPROFILE%\.ollama\models"
for /f "delims=" %%m in ('python installer\helpers.py models') do set "MODELS=%%m"
echo    From %SRCMODELS% : %MODELS%
python installer\pack_models.py "%SRCMODELS%" "%PAYLOAD%\models" %MODELS%
if errorlevel 1 (echo Model packing failed - pull the missing models with ollama first. & pause & exit /b)

echo.
echo [6/7] Offline extras, Urdu voice and clean default settings...
python installer\helpers.py duckdb "%PAYLOAD%\duckdb_ext"
python installer\helpers.py config "%PAYLOAD%\config.json"
REM Urdu offline voice: eSpeak NG. Install it on this PC if missing, then pack it.
set "ESP=%ProgramFiles%\eSpeak NG"
if not exist "%ESP%\espeak-ng.exe" (
    echo    Installing eSpeak NG (offline Urdu voice)...
    winget install -e --id eSpeak-NG.eSpeak-NG --silent --accept-package-agreements --accept-source-agreements
)
if exist "%ESP%\espeak-ng.exe" (
    robocopy "%ESP%" "%PAYLOAD%\espeak" /E /NFL /NDL /NJH /NJS >nul
    echo    eSpeak NG packed for the offline Urdu voice.
) else (
    echo    WARNING: eSpeak NG not found - the offline Urdu voice will be missing in the installer.
)

echo.
echo [7/7] Building SuperAI-Setup.exe (this takes a while - models are big)...
"%ISCC%" installer\SuperAI.iss
if errorlevel 1 (echo Installer build FAILED. & pause & exit /b)

echo.
echo ======================================================================
echo  DONE:  D:\SuperAI_Installer\
echo  Copy the WHOLE folder (SuperAI-Setup.exe + all .bin files) to a USB
echo  drive or another PC and run SuperAI-Setup.exe - no internet needed.
echo ======================================================================
explorer "%~dp0..\SuperAI_Installer"
pause
