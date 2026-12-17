@echo off
cd /d D:\SuperAI
echo Installing Video Studio helpers (voice, ffmpeg, pictures)...
.venv\Scripts\python.exe -m pip install --upgrade edge-tts imageio-ffmpeg pillow
echo.
echo Done. Restart SuperAI, then click "Video Studio".
pause
