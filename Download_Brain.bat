@echo off
title Download SuperAI brain - qwen3:30b-a3b
echo ============================================================
echo  Downloading the new SuperAI brain:  qwen3:30b-a3b
echo  Size: about 18 GB (one time). You will see progress below.
echo  You can keep using the computer while it downloads.
echo ============================================================
echo.

ollama pull qwen3:30b-a3b
if errorlevel 1 goto notfound

echo.
echo ---- Models installed now: ----
ollama list
echo.
echo ============================================================
echo  DONE. If you see  qwen3:30b-a3b  in the list above, it is ready.
echo  Now in SuperAI toolbar, set  Brain model  to:  qwen3:30b-a3b
echo ============================================================
pause
exit /b 0

:notfound
echo.
echo ** Could not run "ollama". It may not be in PATH, or it failed.
echo    - Make sure Ollama is installed and running (the llama icon in the tray).
echo    - Then run this file again.
echo    - If it still fails, send Claude the red text above.
pause
exit /b 1
