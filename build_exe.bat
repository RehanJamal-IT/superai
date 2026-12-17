@echo off
REM Builds SuperAI.exe (a real Windows app) into D:\SuperAI\dist\SuperAI\
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set ICON=
if exist assets\icon.ico set ICON=--icon assets\icon.ico
pyinstaller --noconfirm --windowed --name SuperAI %ICON% ^
  --collect-all rapidocr_onnxruntime ^
  --collect-all pywinauto ^
  --collect-submodules tools --collect-submodules memory --collect-submodules vision ^
  --collect-submodules core --collect-submodules ui ^
  --hidden-import ddgs --hidden-import trafilatura --collect-data trafilatura --collect-data justext ^
  main.py
if errorlevel 1 (echo Build failed & pause & exit /b)
REM the exe keeps its config / memory next to itself: copy existing ones over
if exist config.json copy /y config.json dist\SuperAI\ >nul
if exist data xcopy /e /i /y data dist\SuperAI\data >nul
echo.
echo Built: %~dp0dist\SuperAI\SuperAI.exe
echo (Ollama must still be installed - run.bat / install.bat handle that.)
pause
