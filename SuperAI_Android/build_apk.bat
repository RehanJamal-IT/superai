@echo off
REM ==================================================================
REM  Build SuperAI.apk for your phone (run on the laptop).
REM  Needs Android Studio installed ONCE (it brings Java + Android SDK).
REM  The phone itself never needs internet.
REM ==================================================================
cd /d "%~dp0"
title Building SuperAI.apk
echo Looking for Android Studio and the Android SDK...
set "JAVA_HOME="
set "SDK="
set "NEED_JDK="
for /f "usebackq tokens=1,* delims==" %%a in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0find_tools.ps1"`) do set "%%a=%%b"
if not defined JAVA_HOME (
    echo   Android Studio's Java is too new for the build tool - installing Java 21 ^(one time^)...
    winget install -e --id Microsoft.OpenJDK.21 --accept-package-agreements --accept-source-agreements
    for /f "usebackq tokens=1,* delims==" %%a in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0find_tools.ps1"`) do set "%%a=%%b"
)
if not defined JAVA_HOME (
    echo Java 17/21 not found. Install it:  winget install -e --id Microsoft.OpenJDK.21   then run this again.
    pause & exit /b
)
echo   Java : %JAVA_HOME%
if not defined SDK (
    echo.
    echo Android SDK not found. Open Android Studio once, choose "Standard" setup and let it download the SDK.
    echo ^(Android Studio: More Actions - SDK Manager shows the "Android SDK Location".^)
    pause & exit /b
)
echo   SDK  : %SDK%
REM ---- app signing key (kept in this folder - keep a copy! needed for updates + Google Drive sign-in)
if not exist superai.keystore (
    echo Creating SuperAI signing key...
    "%JAVA_HOME%\bin\keytool.exe" -genkeypair -v -keystore superai.keystore -alias superai -keyalg RSA -keysize 2048 -validity 10000 -storepass superai123 -keypass superai123 -dname "CN=SuperAI, O=Rehan Jamal, C=AE" >nul
)
"%JAVA_HOME%\bin\keytool.exe" -list -v -keystore superai.keystore -alias superai -storepass superai123 | findstr /C:"SHA1:" > SHA1_for_Google.txt
echo.
echo  Package name : com.rehan.superai
type SHA1_for_Google.txt
echo  (needed once for Google Drive setup - see GOOGLE_DRIVE_SETUP.md)
echo.
call gradlew.bat :app:assembleDebug
if errorlevel 1 (echo BUILD FAILED - copy the red error lines to Claude. & pause & exit /b)
copy /y app\build\outputs\apk\debug\app-debug.apk SuperAI.apk >nul
echo.
echo ==================================================================
echo  DONE:  %~dp0SuperAI.apk
echo  Copy it to the phone (USB / WhatsApp to yourself) and tap it to install.
echo ==================================================================
explorer /select,"%~dp0SuperAI.apk"
pause
