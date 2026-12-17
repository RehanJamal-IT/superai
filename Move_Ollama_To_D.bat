@echo off
REM ================================================================
REM  Move Ollama models from C:\Users\<you>\.ollama\models to D:\OllamaModels
REM  SAFE: copies first, checks everything arrived, keeps a backup on C:
REM  until YOU say delete. Nothing else on your PC is touched.
REM ================================================================
setlocal
title Move Ollama models to D:
set "SRC=%USERPROFILE%\.ollama\models"
set "DST=D:\OllamaModels"

echo.
echo  From: %SRC%
echo  To  : %DST%
echo.
if not exist "%SRC%" (
    echo  No models folder on C: - nothing to move.
    goto setenv
)

REM ---- sizes and free space
for /f %%s in ('powershell -NoProfile -Command "[math]::Round((Get-ChildItem -LiteralPath '%SRC%' -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum/1GB,1)"') do set "SIZEGB=%%s"
for /f %%f in ('powershell -NoProfile -Command "[math]::Round((Get-PSDrive D).Free/1GB,1)"') do set "FREEGB=%%f"
echo  Models on C: : %SIZEGB% GB
echo  Free on D:   : %FREEGB% GB
powershell -NoProfile -Command "if (%SIZEGB% -ge %FREEGB%) { exit 1 }"
if errorlevel 1 (
    echo  Not enough free space on D:. Nothing was changed.
    pause & exit /b
)
echo.
set /p OK=Continue? Ollama will be closed for a few minutes. [Y/N]:
if /i not "%OK%"=="Y" exit /b

REM ---- 1. stop Ollama so no file is in use
echo [1/5] Closing Ollama...
taskkill /f /im "ollama app.exe" >nul 2>nul
taskkill /f /im ollama.exe >nul 2>nul
timeout /t 3 >nul

REM ---- 2. copy (merges with models already on D:, skips identical files)
echo [2/5] Copying models to D: (this can take a while)...
if not exist "%DST%" mkdir "%DST%"
robocopy "%SRC%" "%DST%" /E /COPY:DAT /DCOPY:T /R:2 /W:3 /MT:16 /NP /NFL /NDL
if %ERRORLEVEL% GEQ 8 (
    echo  Copy FAILED. Your models on C: are untouched. Nothing else changed.
    pause & exit /b
)

REM ---- 3. verify every file arrived (dry run must find nothing left to copy)
echo [3/5] Verifying...
robocopy "%SRC%" "%DST%" /E /L /NJH /NJS /NFL /NDL /R:0 >nul
if %ERRORLEVEL% NEQ 0 (
    echo  Verification found differences. Your models on C: are untouched.
    pause & exit /b
)
echo  All files verified on D:.

REM ---- 4. keep the C: copy as a backup (renamed) for now
echo [4/5] Keeping old C: copy as backup...
ren "%SRC%" "models_OLD_backup"

:setenv
REM ---- 5. tell Ollama (and everything else) to use D:
echo [5/5] Pointing Ollama to D:...
setx OLLAMA_MODELS "%DST%" >nul
set "OLLAMA_MODELS=%DST%"
start "" /min ollama serve
timeout /t 5 >nul
echo.
echo  Models Ollama can see now:
ollama list
echo.
echo ================================================================
echo  If your models are listed above, everything works from D:.
echo  Backup still on C: at %USERPROFILE%\.ollama\models_OLD_backup
echo ================================================================
if not exist "%USERPROFILE%\.ollama\models_OLD_backup" goto done
set /p DEL=Delete the C: backup now to free space? (only if the list above looks right) [y/N]:
if /i "%DEL%"=="y" (
    rmdir /s /q "%USERPROFILE%\.ollama\models_OLD_backup"
    echo  Backup deleted - C: space freed.
) else (
    echo  Backup kept. Run this file again later, or delete that folder yourself.
)
:done
echo.
echo  Tip: restart the Ollama app from the Start menu once so its tray icon uses D: too.
pause
