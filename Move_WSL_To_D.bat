@echo off
title Move WSL to D:
echo.
echo  Moves your WSL Linux disks from C: to D:\WSL
echo  Close Linux terminals, VS Code WSL windows and Docker Desktop first.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Move_WSL_To_D.ps1"
echo.
pause
