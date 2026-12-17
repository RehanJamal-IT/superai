@echo off
REM ================================================================
REM  Move LM Studio data (C:\Users\<you>\.lmstudio) to D:\LMStudio
REM  LM Studio has no setting for this folder, so we use a Windows
REM  "junction": LM Studio still opens C:\Users\<you>\.lmstudio, but
REM  the files really live on D:. Models, chats, settings all keep working.
REM  SAFE: copy -> verify -> keep backup on C: until YOU say delete.
REM ================================================================
setlocal
title Move LM Studio to D:
set "SRC=%USERPROFILE%\.lmstudio"
set "DST=D:\LMStudio"
set "BAK=%USERPROFILE%\.lmstudio_OLD_backup"

echo.
echo  From: %SRC%
echo  To  : %DST%
echo.

REM ---- already moved?
dir /AL /B "%USERPROFILE%" 2>nul | findstr /X /I ".lmstudio" >nul
if not errorlevel 1 (
    echo  .lmstudio is already a link to D: - nothing to move.
    goto cleanup
)
if not exist "%SRC%" (
    echo  No .lmstudio folder on C: - nothing to move.
    pause & exit /b
)

REM ---- sizes and free space
for /f %%s in ('powershell -NoProfile -Command "[math]::Round((Get-ChildItem -LiteralPath '%SRC%' -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum/1GB,1)"') do set "SIZEGB=%%s"
for /f %%f in ('powershell -NoProfile -Command "[math]::Round((Get-PSDrive D).Free/1GB,1)"') do set "FREEGB=%%f"
echo  LM Studio data on C: : %SIZEGB% GB
echo  Free on D:           : %FREEGB% GB
powershell -NoProfile -Command "if (%SIZEGB% -ge %FREEGB%) { exit 1 }"
if errorlevel 1 (
    echo  Not enough free space on D:. Nothing was changed.
    pause & exit /b
)
echo.
set /p OK=Continue? LM Studio will be closed. [Y/N]:
if /i not "%OK%"=="Y" exit /b

REM ---- 1. close LM Studio and its background server
echo [1/5] Closing LM Studio...
taskkill /f /im "LM Studio.exe" >nul 2>nul
taskkill /f /im lms.exe >nul 2>nul
taskkill /f /im llmster.exe >nul 2>nul
timeout /t 4 >nul

REM ---- 2. copy everything (hidden files too)
echo [2/5] Copying to D: (this can take a while)...
if not exist "%DST%" mkdir "%DST%"
robocopy "%SRC%" "%DST%" /E /COPY:DAT /DCOPY:T /XJ /R:2 /W:3 /MT:16 /NP /NFL /NDL
if %ERRORLEVEL% GEQ 8 (
    echo  Copy FAILED. Your LM Studio on C: is untouched.
    pause & exit /b
)

REM ---- 3. verify (1=still to copy, 4=mismatch, 8+=error; 2=extra files on D: is fine)
echo [3/5] Verifying...
robocopy "%SRC%" "%DST%" /E /XJ /L /NJH /NJS /NFL /NDL /R:0 >nul
set /a "BAD=%ERRORLEVEL% & 13"
if %BAD% NEQ 0 (
    echo  Verification found missing files. Your LM Studio on C: is untouched.
    pause & exit /b
)
echo  All files verified on D:.

REM ---- 4. keep C: copy as backup
echo [4/5] Keeping old C: copy as backup...
ren "%SRC%" ".lmstudio_OLD_backup"
if exist "%SRC%" (
    echo  Could not rename the C: folder - a program is still using it.
    echo  Close LM Studio completely ^(also from the tray^) and run this again. Nothing was changed.
    pause & exit /b
)

REM ---- 5. create the junction C:\Users\<you>\.lmstudio  ->  D:\LMStudio
echo [5/5] Linking C:\...\.lmstudio to D:\LMStudio...
mklink /J "%SRC%" "%DST%"
if errorlevel 1 (
    echo  Link failed - putting everything back as it was.
    ren "%BAK%" ".lmstudio"
    pause & exit /b
)
REM the "lms" command line tool also looks here - nothing else to change

:cleanup
echo.
echo ================================================================
echo  Done. Open LM Studio and check "My Models" - all models should be there.
echo  Files now live in %DST%
echo ================================================================
if not exist "%BAK%" goto done
echo.
echo  Open LM Studio NOW and check your models, then come back here.
set /p DEL=Everything OK in LM Studio? Delete the C: backup to free space? [y/N]:
if /i "%DEL%"=="y" (
    rmdir /s /q "%BAK%"
    echo  Backup deleted - C: space freed.
) else (
    echo  Backup kept at %BAK% - run this file again later to delete it.
)
:done
pause
