@echo off
cd /d "%~dp0"
echo ================================================================
echo  Install the LOCAL music engine (ACE-Step 1.5) - text -> music mp3
echo ================================================================
echo  Downloads: the program (small), its own Python + libraries (about 5 GB), and the music model on first use (about 10 GB).
echo  Free, MIT licence (see github.com/ACE-Step/ACE-Step-1.5). Runs on your RTX card. Needs internet only for this step.
echo  It is installed in D:\SuperAI\ext\ACE-Step-1.5 and does not touch SuperAI's own Python.
echo.
set /p OK=Download and install now? (y/n): 
if /i not "%OK%"=="y" exit /b
if not exist ext mkdir ext
if not exist logs mkdir logs
where uv >nul 2>nul
if errorlevel 1 (
  echo Installing uv ^(a small Python tool manager from astral.sh^) ...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
if not exist ext\ACE-Step-1.5\pyproject.toml (
  echo Downloading ACE-Step from GitHub ...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest https://github.com/ACE-Step/ACE-Step-1.5/archive/refs/heads/main.zip -OutFile ext\ace.zip; Expand-Archive ext\ace.zip -DestinationPath ext -Force; Rename-Item ext\ACE-Step-1.5-main ACE-Step-1.5; Remove-Item ext\ace.zip"
)
cd ext\ACE-Step-1.5
echo Installing its libraries (uv sync) - this takes several minutes ...
uv sync
echo.
if errorlevel 1 (echo Something failed - send Claude the red text above.) else (echo DONE. Restart SuperAI and ask: make 5 minutes instrumental music with flute and handpan. The FIRST song also downloads the model, so it takes longer.)
pause
