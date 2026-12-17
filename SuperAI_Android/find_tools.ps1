# Finds a Java that Gradle 8.14 can use (JDK 17 or 21) and the Android SDK.
# Writes local.properties and prints:  JAVA_HOME=...  /  SDK=...  /  NEED_JDK=1 (if only a too-new Java exists)
$ErrorActionPreference = 'SilentlyContinue'

function JavaMajor($jh) {
  # Every JDK has a "release" file: JAVA_VERSION="21.0.12"  (more reliable than running java -version)
  $rel = Join-Path $jh 'release'
  if (Test-Path $rel) {
    $line = Get-Content $rel | Where-Object { $_ -match '^JAVA_VERSION=' } | Select-Object -First 1
    if ($line -match '"(\d+)') { return [int]$Matches[1] }
  }
  $out = cmd /c "`"$(Join-Path $jh 'bin\java.exe')`" -version 2>&1" | Out-String
  if ($out -match 'version "(\d+)') { return [int]$Matches[1] }
  return 0
}

# 1) a separate JDK 21 / 17 (Microsoft, Adoptium/Temurin, Oracle, Zulu, ...)
$cands = @()
foreach ($root in "$env:ProgramFiles\Microsoft", "${env:ProgramFiles(x86)}\Microsoft", "$env:ProgramFiles\Eclipse Adoptium", "$env:ProgramFiles\Java",
                  "$env:ProgramFiles\Zulu", "$env:ProgramFiles\BellSoft", "$env:ProgramFiles\Amazon Corretto") {
  Get-ChildItem $root -Directory | ForEach-Object { if (Test-Path (Join-Path $_.FullName 'bin\java.exe')) { $cands += $_.FullName } }
}
if ($env:JAVA_HOME) { $cands += $env:JAVA_HOME }
# 2) Android Studio's own Java (may be too new for Gradle 8.14)
foreach ($s in "$env:ProgramFiles\Android\Android Studio", "D:\Android Maker APK", "$env:LOCALAPPDATA\Programs\Android Studio") {
  if (Test-Path (Join-Path $s 'jbr\bin\java.exe')) { $cands += (Join-Path $s 'jbr') }
}
$java = $null
foreach ($c in $cands) { $m = JavaMajor $c; if ($m -ge 17 -and $m -le 24) { $java = $c; break } }
if (-not $java -and $cands.Count -gt 0) { "NEED_JDK=1" }

# Android SDK
$sdkDirs = @($env:ANDROID_HOME, $env:ANDROID_SDK_ROOT, "$env:LOCALAPPDATA\Android\Sdk", "D:\Android Maker APK",
             "D:\Android Maker APK\Sdk", "D:\Android\Sdk", "D:\AndroidSdk", "C:\Android\Sdk") | Where-Object { $_ }
$sdk = $sdkDirs | Where-Object { (Test-Path (Join-Path $_ 'platform-tools')) -or (Test-Path (Join-Path $_ 'platforms')) } | Select-Object -First 1
if ($sdk) {
  $escaped = $sdk -replace '\\', '\\' -replace ':', '\:'
  "sdk.dir=$escaped" | Set-Content -Encoding ASCII (Join-Path $PSScriptRoot 'local.properties')
}
"JAVA_SEEN=" + (($cands | ForEach-Object { "$_ [Java $(JavaMajor $_)]" }) -join ' ; ') -replace '[()]', ''
"JAVA_HOME=$java"
"SDK=$sdk"
