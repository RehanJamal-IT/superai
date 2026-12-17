@echo off
cd /d "%~dp0"
echo Downloading the FAST brain for SuperAI (about 5 GB, needs internet, one time).
echo It answers short and simple requests quickly. Hard tasks still use your big brain.
echo.
if exist "ollama\ollama.exe" (
  echo Using SuperAI's own engine - keep SuperAI OPEN while this downloads.
  set OLLAMA_HOST=127.0.0.1:11435
  set OLLAMA_MODELS=%~dp0models
  "ollama\ollama.exe" pull qwen3:8b
) else (
  ollama pull qwen3:8b
)
echo.
echo Done. Restart SuperAI. (To turn the fast brain off, set fast_model to empty in config.)
pause
