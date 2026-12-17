@echo off
setlocal
echo Copy SuperAI SOURCE CODE to a USB (no models, no data, no logs).
set /p L=Type the USB drive letter (example E): 
if not exist %L%:\ (echo Drive %L%: not found & pause & exit /b 1)
set DST=%L%:\SuperAI_source
robocopy D:\SuperAI "%DST%" /E /XD data logs __pycache__ .git venv .venv node_modules /XF *.bak* *.pyc *.gguf *.safetensors *.mp4 *.zip /R:1 /W:1
echo.
echo Done: %DST%
echo (Your chat history/memory in D:\SuperAI\data was NOT copied. Copy data\history.db yourself if you want it.)
pause
