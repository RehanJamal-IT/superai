@echo off
REM ===========================================================================
REM  Builds SuperAI_Market.exe - a standalone Windows system-tray market widget.
REM  Run this on WINDOWS (double-click). Output: D:\SuperAI\dist\SuperAI_Market\
REM ===========================================================================
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (echo Run install.bat first. & pause & exit /b)
call .venv\Scripts\activate.bat

REM make sure PyInstaller + yfinance are available
pip install pyinstaller yfinance --quiet

set ICON=
if exist assets\icon.ico set ICON=--icon assets\icon.ico

pyinstaller --noconfirm --windowed --name SuperAI_Market %ICON% ^
  --collect-submodules tools --collect-submodules core ^
  --hidden-import yfinance --collect-data yfinance ^
  market_widget.py

if errorlevel 1 (echo Build failed & pause & exit /b)

REM keep the widget's config/data next to the exe so it reuses your watchlist
if exist config.json copy /y config.json dist\SuperAI_Market\ >nul
if exist data mkdir dist\SuperAI_Market\data >nul 2>&1
echo.
echo ============================================================
echo  Built: %~dp0dist\SuperAI_Market\SuperAI_Market.exe
echo  Double-click it - the price dot appears near the clock.
echo  Right-click the tray icon for prices / mini ticker / quit.
echo ============================================================
pause
