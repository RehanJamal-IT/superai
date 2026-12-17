@echo off
title Install SuperAI voice (speech-to-text)
cd /d "%~dp0"
echo ============================================================
echo  Installing SuperAI voice input (offline speech-to-text).
echo  One time. Needs internet to download the libraries + model.
echo ============================================================
echo.
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat

echo Installing libraries ...
python -m pip install --upgrade pip
python -m pip install faster-whisper sounddevice soundfile
if errorlevel 1 goto fail

echo.
echo Downloading the speech model (small) ...
python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='auto', compute_type='auto'); print('model ready')"
if errorlevel 1 (
  echo GPU load failed, trying CPU model ...
  python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8'); print('model ready (cpu)')"
)

echo.
echo ============================================================
echo  DONE. Open SuperAI and press the  🎙 Talk  button.
echo  Speak, pause, and SuperAI will answer out loud.
echo ============================================================
pause
exit /b 0

:fail
echo.
echo ** Install failed. Send Claude the red text above.
pause
exit /b 1
