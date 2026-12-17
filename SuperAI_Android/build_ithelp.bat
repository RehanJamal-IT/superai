@echo off
REM ==================================================================
REM  Build the EMPLOYEE "IT Help" app (METAC_IT_Help.apk).
REM  Employees install it, report IT problems with photos -> e-mail to you
REM  -> SuperAI makes the ticket + AI advice.  Free, no server.
REM  First: SuperAI > IT desk > Helpdesk > "Employee app" > Save
REM ==================================================================
cd /d "%~dp0"
title Building IT Help app
if not exist ithelp.properties (
    echo.
    echo  ithelp.properties not found.
    echo  Open SuperAI ^> IT desk ^> Helpdesk ^> "Employee app", type your e-mail, press Save. Then run this again.
    pause & exit /b
)
echo Settings:
type ithelp.properties
echo.
echo Looking for Java and the Android SDK...
set "JAVA_HOME="
set "SDK="
for /f "usebackq tokens=1,* delims==" %%a in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0find_tools.ps1"`) do set "%%a=%%b"
if not defined JAVA_HOME (
    echo   Installing Java 21 ^(one time^)...
    winget install -e --id Microsoft.OpenJDK.21 --accept-package-agreements --accept-source-agreements
    for /f "usebackq tokens=1,* delims==" %%a in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0find_tools.ps1"`) do set "%%a=%%b"
)
if not defined JAVA_HOME (echo Java 17/21 not found. & pause & exit /b)
if not defined SDK (echo Android SDK not found - open Android Studio once. & pause & exit /b)
echo   Java : %JAVA_HOME%
echo   SDK  : %SDK%
if not exist superai.keystore (
    "%JAVA_HOME%\bin\keytool.exe" -genkeypair -v -keystore superai.keystore -alias superai -keyalg RSA -keysize 2048 -validity 10000 -storepass superai123 -keypass superai123 -dname "CN=SuperAI, O=Rehan Jamal, C=AE" >nul
)
call gradlew.bat :ithelp:assembleRelease
if errorlevel 1 (echo BUILD FAILED - copy the red error lines to Claude. & pause & exit /b)
copy /y ithelp\build\outputs\apk\release\ithelp-release.apk METAC_IT_Help.apk >nul
echo.
echo ==================================================================
echo  DONE:  %~dp0METAC_IT_Help.apk
echo  Give it to employees (WhatsApp / e-mail / shared folder link)
echo  or push it with Intune: Apps ^> Android ^> Line-of-business app.
echo  On the phone: allow "Install unknown apps" for WhatsApp/Files once.
echo ==================================================================
explorer /select,"%~dp0METAC_IT_Help.apk"
pause
