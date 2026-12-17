@echo off
title C: drive space scan
echo.
echo  Measuring what uses space on C: ...  (read-only, deletes nothing)
echo  This can take 2-10 minutes.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0C_Drive_Scan.ps1"
echo.
echo  Done. Tell Claude: "report ready"
pause
