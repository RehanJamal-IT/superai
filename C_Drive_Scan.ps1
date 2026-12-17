# C: drive space report  -> D:\SuperAI\C_drive_report.txt
# Read-only: it only MEASURES sizes. Nothing is deleted or changed.
$ErrorActionPreference = 'SilentlyContinue'
$out = Join-Path $PSScriptRoot 'C_drive_report.txt'
$lines = New-Object System.Collections.Generic.List[string]

function SizeOf($path) {
    $sum = 0L
    if ($PSVersionTable.PSVersion.Major -ge 6) {
        $opts = New-Object System.IO.EnumerationOptions
        $opts.RecurseSubdirectories = $true
        $opts.IgnoreInaccessible = $true
        $opts.AttributesToSkip = [System.IO.FileAttributes]::ReparsePoint   # don't follow junctions (e.g. .lmstudio -> D:)
        foreach ($f in [System.IO.Directory]::EnumerateFiles($path, '*', $opts)) {
            try { $sum += ([System.IO.FileInfo]$f).Length } catch {}
        }
    } else {
        $m = Get-ChildItem -LiteralPath $path -Recurse -Force -File -ErrorAction SilentlyContinue |
             Measure-Object Length -Sum
        if ($m.Sum) { $sum = [int64]$m.Sum }
    }
    return [int64]$sum
}

function Section($title, $parent, $top) {
    Write-Host "Scanning $title ..."
    $lines.Add('')
    $lines.Add("===== $title ($parent) =====")
    $rows = @(foreach ($d in Get-ChildItem -LiteralPath $parent -Force -Directory -Attributes !ReparsePoint) {
        [pscustomobject]@{ GB = [math]::Round((SizeOf $d.FullName) / 1GB, 2); Path = $d.FullName }
    })
    foreach ($f in Get-ChildItem -LiteralPath $parent -Force -File | Where-Object Length -gt 500MB) {
        $rows += [pscustomobject]@{ GB = [math]::Round($f.Length / 1GB, 2); Path = $f.FullName + '  (file)' }
    }
    $rows | Sort-Object GB -Descending | Select-Object -First $top | ForEach-Object {
        $lines.Add(('{0,9:N2} GB  {1}' -f $_.GB, $_.Path))
    }
}

$c = Get-PSDrive C
$lines.Add("C: drive report  $(Get-Date)")
$lines.Add(('Used {0:N1} GB  |  Free {1:N1} GB  |  Total {2:N1} GB' -f ($c.Used/1GB), ($c.Free/1GB), (($c.Used+$c.Free)/1GB)))

# big system files
$lines.Add('')
$lines.Add('===== Big system files =====')
foreach ($s in 'C:\hiberfil.sys','C:\pagefile.sys','C:\swapfile.sys') {
    $i = Get-Item -LiteralPath $s -Force
    if ($i) { $lines.Add(('{0,9:N2} GB  {1}' -f ($i.Length/1GB), $s)) }
}

Section 'C:\ top level'        'C:\'                          25
Section 'Your user folder'     $env:USERPROFILE               30
Section 'AppData\Local'        "$env:USERPROFILE\AppData\Local"   30
Section 'AppData\Roaming'      "$env:USERPROFILE\AppData\Roaming" 20
Section 'ProgramData'          'C:\ProgramData'               15

# known cache / junk places
$lines.Add('')
$lines.Add('===== Known caches and temporary files =====')
$known = @(
  "$env:TEMP", 'C:\Windows\Temp', 'C:\Windows\SoftwareDistribution\Download',
  'C:\$Recycle.Bin', "$env:LOCALAPPDATA\pip\Cache", "$env:LOCALAPPDATA\npm-cache", "$env:APPDATA\npm-cache",
  "$env:USERPROFILE\.cache\huggingface", "$env:USERPROFILE\.cache", "$env:LOCALAPPDATA\NVIDIA\DXCache",
  "$env:LOCALAPPDATA\D3DSCache", "$env:LOCALAPPDATA\CrashDumps", "$env:LOCALAPPDATA\Docker",
  "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Cache", "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Cache",
  "$env:USERPROFILE\Downloads", "$env:USERPROFILE\.ollama", "$env:USERPROFILE\.lmstudio_OLD_backup",
  "$env:USERPROFILE\.ollama\models_OLD_backup", 'C:\Windows\Installer', 'C:\Windows.old'
)
foreach ($k in $known) {
    if (Test-Path -LiteralPath $k) {
        $lines.Add(('{0,9:N2} GB  {1}' -f ((SizeOf $k)/1GB), $k))
    }
}

$lines | Set-Content -LiteralPath $out -Encoding UTF8
Write-Host ''
Write-Host "Report saved: $out"
