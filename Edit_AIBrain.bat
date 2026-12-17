@echo off
cd /d "%~dp0"
echo Opening the aibrain recipe. Change the text between the SYSTEM quotes = change how it behaves.
echo Save and close Notepad when done.
copy /y aibrain\Modelfile aibrain\Modelfile.bak_edit >nul
notepad aibrain\Modelfile
echo.
set /p GO=Apply your changes to aibrain now? (y/n): 
if /i "%GO%"=="y" (ollama create aibrain -f aibrain\Modelfile) else (echo Not applied. Run this file again to apply.)
echo.
pause
