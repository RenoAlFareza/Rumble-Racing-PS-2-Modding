param(
    [switch]$Rebuild,
    [switch]$Fullscreen,
    [switch]$SlowBoot,
    [switch]$Vanilla,
    [switch]$DryRun,
    [string]$Pcsx2Path = 'C:\Program Files\PCSX2\pcsx2-qt.exe'
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

if ($Vanilla) {
    $TargetBin = Join-Path $Root '01_master\Rumble Racing (Europe) (En,Fr,De).bin'
    $Label = 'Vanilla Master (SLES-50120)'
} else {
    $TargetBin = Join-Path $Root 'dist\rumble_mod_test.bin'
    $Label = 'Rumble Racing Mod v0.3.0 (SLES-50120)'

    $NeedsBuild = $Rebuild -or (-not (Test-Path $TargetBin))
    if ($NeedsBuild) {
        if ($DryRun) {
            Write-Host "[DryRun] Akan menjalankan build: python `"$Root\tools\build.py`""
        } else {
            Write-Host "Merakit ulang mod sebelum menjalankan PCSX2..."
            & python (Join-Path $Root 'tools\build.py')
            if ($LASTEXITCODE -ne 0) {
                throw "Build gagal (exit code $LASTEXITCODE)."
            }
        }
    }
}

if (-not (Test-Path $Pcsx2Path)) {
    throw "PCSX2 tidak ditemukan di: $Pcsx2Path"
}
if (-not (Test-Path $TargetBin)) {
    throw "File BIN tidak ditemukan di: $TargetBin"
}

$BootFlag = if ($SlowBoot) { '-slowboot' } else { '-fastboot' }
$ArgList = @($BootFlag)
if ($Fullscreen) {
    $ArgList += '-fullscreen'
}
$QuotedBin = "`"$TargetBin`""
$ArgList += $QuotedBin

Write-Host "Target : $Label"
Write-Host "PCSX2  : $Pcsx2Path"
Write-Host "Args   : $($ArgList -join ' ')"

if ($DryRun) {
    Write-Host "[DryRun] OK — siap dijalankan tanpa membuka GUI."
    exit 0
}

Start-Process -FilePath $Pcsx2Path -ArgumentList $ArgList | Out-Null

Write-Host ""
Write-Host "PCSX2 sudah dibuka! Yang aktif di Mod v0.3.0:"
Write-Host "  1. Fast Boot & Total Unlock: Langsung masuk menu/balapan, semua 16 trek & 36 mobil terbuka!"
Write-Host "  2. Track Baru ke-16 (Midnight Touge Drift / DA4.TRK) + The Gauntlet Cyber Storm Chaos (DA2.TRK)"
Write-Host "  3. 5 Power-Up Kustom: Slipstream Grapple, Gravity Slam, Stunt Overclock, Turbo Leech, Phase Ghost"
Write-Host "  4. Rintangan Solid (16 buah) + Nightmare AI (No Mercy) + Built-in P1 AI Auto-Drive (ubah di mods/gameplay.yaml)"
Write-Host "  5. Livery baru Rookie Class A: Widow Maker (biru neon), The Banger (hitam-emas), Gamecus (oranye sunset)."
