@echo off
setlocal
echo Copy the Mac files (MacPort folder + google_client.json) to a USB.
set /p L=Type the USB drive letter (example E): 
set L=%L::=%
if not exist %L%:\ (echo Drive %L%: not found & pause & exit /b 1)
set DST=%L%:\MacPort
robocopy "%~dp0." "%DST%" /E /R:1 /W:1 /NFL /NDL /NJH /NJS
echo.
if exist "%DST%\google_client.json" (echo OK - copied to %DST%) else (echo FAILED - google_client.json not copied)
explorer "%DST%"
pause
