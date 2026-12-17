# Move WSL Linux distros from C: to D:\WSL  (safe: optional backup, asks before every step)
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'          # make wsl.exe print normal text
$Target = 'D:\WSL'

function Ask($q) { (Read-Host "$q [Y/N]").Trim().ToUpper() -eq 'Y' }
function GB($n) { '{0:N1} GB' -f ($n / 1GB) }

Write-Host ''
Write-Host '=== WSL distros on this PC ===' -ForegroundColor Cyan
$lxss = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
if (-not (Test-Path $lxss)) { Write-Host 'No WSL distros found.'; return }

$list = foreach ($k in Get-ChildItem $lxss) {
    $p = Get-ItemProperty $k.PSPath
    if (-not $p.DistributionName) { continue }
    $base = $p.BasePath -replace '^\\\\\?\\', ''
    $vhd = Get-ChildItem -LiteralPath $base -Filter *.vhdx -ErrorAction SilentlyContinue | Select-Object -First 1
    [pscustomobject]@{
        Name = $p.DistributionName; Base = $base
        Vhdx = if ($vhd) { $vhd.FullName } else { '' }
        Size = if ($vhd) { $vhd.Length } else { 0 }
    }
}
$list | ForEach-Object { '{0,-22} {1,10}  {2}' -f $_.Name, (GB $_.Size), $_.Base } | Write-Host

$onC = @($list | Where-Object { $_.Base -like 'C:*' -and $_.Vhdx })
if (-not $onC) { Write-Host "`nNothing on C: to move. All good." -ForegroundColor Green; return }

# Docker Desktop's own distros must be moved from Docker's settings, not here
$docker = @($onC | Where-Object { $_.Name -like 'docker-desktop*' })
$move   = @($onC | Where-Object { $_.Name -notlike 'docker-desktop*' })
if ($docker) {
    Write-Host "`nDocker Desktop disks found ($(($docker.Name) -join ', '))." -ForegroundColor Yellow
    Write-Host '  Move these inside Docker Desktop: Settings > Resources > Advanced > Disk image location = D:\WSL\Docker'
}
if (-not $move) { return }

# does this WSL support --move ?
$help = (wsl.exe --help) -join "`n"
if ($help -notmatch '--move') {
    Write-Host "`nYour WSL is too old for safe moving. Updating WSL first..." -ForegroundColor Yellow
    if (Ask 'Run "wsl --update" now?') { wsl.exe --update } else { return }
    $help = (wsl.exe --help) -join "`n"
    if ($help -notmatch '--move') { Write-Host 'Still no --move support. Restart PC and run again.'; return }
}

$need = ($move | Measure-Object Size -Sum).Sum
$free = (Get-PSDrive D).Free
Write-Host "`nTo move: $(GB $need)   Free on D: $(GB $free)"
if ($need * 2.1 -gt $free) { Write-Host 'Not enough space on D: for move + backup.' -ForegroundColor Red; return }

$backup = Ask 'Make a backup copy (.tar on D:) first? Recommended'
New-Item -ItemType Directory -Force -Path $Target, "$Target\backup" | Out-Null

foreach ($d in $move) {
    Write-Host "`n--- $($d.Name)  ($(GB $d.Size)) ---" -ForegroundColor Cyan
    if (-not (Ask "Move $($d.Name) to $Target\$($d.Name)?")) { continue }

    Write-Host 'Stopping WSL (close your Linux terminals / Docker first)...'
    wsl.exe --shutdown
    Start-Sleep 3

    if ($backup) {
        $tar = "$Target\backup\$($d.Name)_$(Get-Date -f yyyyMMdd).tar"
        Write-Host "Backing up to $tar (can take several minutes)..."
        wsl.exe --export $d.Name $tar
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $tar)) { Write-Host 'Backup failed - skipping this distro, nothing changed.' -ForegroundColor Red; continue }
        wsl.exe --shutdown
    }

    $dest = "$Target\$($d.Name)"
    Write-Host "Moving to $dest ..."
    wsl.exe --manage $d.Name --move $dest
    if ($LASTEXITCODE -ne 0) { Write-Host 'Move failed - your distro is still on C: and works as before.' -ForegroundColor Red; continue }

    # verify it starts from D:
    $ok = (wsl.exe -d $d.Name -- echo WSL_OK) -join ''
    if ($ok -match 'WSL_OK') {
        Write-Host "$($d.Name) now runs from D: - OK" -ForegroundColor Green
    } else {
        Write-Host "$($d.Name) moved but did not answer. Restart PC and try: wsl -d $($d.Name)" -ForegroundColor Yellow
        Write-Host "Backup (if made) is in $Target\backup"
    }
}

Write-Host "`n=== After ===" -ForegroundColor Cyan
foreach ($k in Get-ChildItem $lxss) {
    $p = Get-ItemProperty $k.PSPath
    if ($p.DistributionName) { '{0,-22} {1}' -f $p.DistributionName, ($p.BasePath -replace '^\\\\\?\\', '') | Write-Host }
}
if ($backup) {
    Write-Host "`nWhen you have used Linux for a few days without problems, you can delete $Target\backup to free space on D:."
}
