@echo off
echo Installs FREE pro video editors using Windows winget. You can close this window to cancel.
echo.
echo 1) Kdenlive (open source editor)
winget install --id KDE.Kdenlive -e --accept-package-agreements --accept-source-agreements
echo.
echo 2) Shotcut (open source editor)
winget install --id Meltytech.Shotcut -e --accept-package-agreements --accept-source-agreements
echo.
echo For DaVinci Resolve (best free colour + effects) download it yourself from blackmagicdesign.com (free, needs a form).
echo If winget says "No package found", download the editor from its website instead.
pause
