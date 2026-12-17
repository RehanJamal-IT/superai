@echo off
title Install Urdu voice for SuperAI (Uzma online + eSpeak offline)
cd /d "%~dp0"
echo ============================================================
echo  Installing Urdu voices for SuperAI:
echo    1) Microsoft Uzma  - natural, used when you have internet
echo    2) eSpeak NG       - free offline voice, used with no internet
echo ============================================================
echo.

echo [1/2] Installing the natural online voice (edge-tts) ...
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python -m pip install --upgrade edge-tts
if errorlevel 1 echo    (edge-tts install had a problem - online Uzma may not work)

echo.
echo [2/2] Installing the offline voice (eSpeak NG) ...
winget install --id eSpeak-NG.eSpeak-NG --accept-source-agreements --accept-package-agreements --silent -e
if errorlevel 1 (
  echo    winget did not work. Download eSpeak NG manually:
  echo       https://github.com/espeak-ng/espeak-ng/releases/latest   ^(espeak-ng.msi^)
)

echo.
echo ============================================================
echo  DONE. Restart SuperAI once.
echo  Urdu answers will use Uzma when online, eSpeak when offline.
echo  Press the Play button (or turn on Auto-read) on an Urdu reply.
echo ============================================================
pause
exit /b 0
