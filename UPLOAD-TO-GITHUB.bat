@echo off
chcp 65001 >nul
title SuperAI - upload to GitHub
cd /d "%~dp0"
echo.
echo  Uploads THIS folder (%CD%) to your PUBLIC GitHub repository "superai".
echo  Private files are never uploaded: settings/API keys, Google sign-in files, the IT desk data,
echo  AI models, .venv, builds, APKs and the Android signing key (see .gitignore).
echo  First time: the browser opens, you log in to GitHub and approve.
echo.
pause
if not exist ".gitignore" ( echo .gitignore is missing - stopped, nothing uploaded. & pause & exit /b 1 )
where git >nul 2>nul || (echo Installing Git... & winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements)
where gh  >nul 2>nul || (echo Installing GitHub CLI... & winget install -e --id GitHub.cli --accept-package-agreements --accept-source-agreements)
set "PATH=%PATH%;%ProgramFiles%\Git\cmd;%ProgramFiles%\GitHub CLI"
gh auth status >nul 2>nul || gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git
for /f "delims=" %%u in ('gh api user --jq .login') do set "ME=%%u"
if not exist ".git" git init -b main
git config user.name "Rehan Jamal"
git config user.email "%ME%@users.noreply.github.com"
git add -A
rem ---- safety check: stop if a password, key or private file would be uploaded ----
git ls-files > "%TEMP%\superai-files.txt"
findstr /I /R "config\.json google_client \.keystore token.*\.json \.env$" "%TEMP%\superai-files.txt" >nul && (
  echo.
  echo  STOPPED: a private file would be uploaded:
  findstr /I /R "config\.json google_client \.keystore token.*\.json \.env$" "%TEMP%\superai-files.txt"
  git reset -q
  pause & exit /b 1
)
git grep -I -n -E "sk-ant-[A-Za-z0-9_-]{10}|AIza[0-9A-Za-z_-]{30}|ghp_[A-Za-z0-9]{20}|GOCSPX-|BEGIN [A-Z ]*PRIVATE KEY|[0-9]{8,10}:AA[A-Za-z0-9_-]{30}" --cached > "%TEMP%\superai-secrets.txt"
for %%A in ("%TEMP%\superai-secrets.txt") do if %%~zA GTR 0 (
  echo.
  echo  STOPPED: something that looks like a password / API key is in these lines:
  type "%TEMP%\superai-secrets.txt"
  echo  Remove it from the code ^(keep keys in Settings^), then run this again.
  git reset -q
  pause & exit /b 1
)
git commit -m "SuperAI update %DATE%" >nul 2>nul
gh repo view "%ME%/superai" >nul 2>nul || gh repo create superai --public --description "SuperAI - my own local AI for Windows: IT help desk, tickets, assets, market and auto-trade, web studio, voice, vision"
git remote remove origin >nul 2>nul
git remote add origin "https://github.com/%ME%/superai.git"
git push -u origin main
echo.
echo  Done:  https://github.com/%ME%/superai
start "" "https://github.com/%ME%/superai"
pause
