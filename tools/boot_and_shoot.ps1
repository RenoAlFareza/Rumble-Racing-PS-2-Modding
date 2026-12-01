Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$ErrorActionPreference = 'Stop'

$cue = 'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\RR_obstacles.cue'
$exe = 'C:\Program Files\PCSX2\pcsx2-qt.exe'
$log = 'C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt'

$before = if (Test-Path $log) { (Get-Item $log).LastWriteTime } else { [datetime]::MinValue }
Write-Host "emulog before: $before"

$p = Start-Process -FilePath $exe -ArgumentList @('-batch','-slowboot','-fullscreen',$cue) -PassThru
Write-Host "started pid $($p.Id)"

Start-Sleep -Seconds 45
$p.Refresh()
Write-Host "hasExited: $($p.HasExited)"
if (-not $p.HasExited) {
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $out = 'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\pcsx2_screen.png'
    $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "screenshot saved: $out"
}
Start-Sleep -Seconds 3
$after = if (Test-Path $log) { (Get-Item $log).LastWriteTime } else { [datetime]::MinValue }
Write-Host "emulog after: $after  changed=$($after -ne $before)"

if (-not $p.HasExited) { Write-Host "leaving game running (pid $($p.Id))" }
