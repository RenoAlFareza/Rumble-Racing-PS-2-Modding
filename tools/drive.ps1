param(
  [string]$Bin = 'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\RR_obstacles.bin',
  [int]$BootWait = 32,
  [string]$Keys = '',
  [int]$StepWait = 3,
  [string]$Shot = 'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shot.png'
)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

function Grab([string]$path) {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
  $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose()
  Write-Host "shot -> $path"
}

$alive = Get-Process -Name pcsx2-qt -ErrorAction SilentlyContinue
if (-not $alive) {
  $exe = 'C:\Program Files\PCSX2\pcsx2-qt.exe'
  $p = Start-Process -FilePath $exe -ArgumentList @('-fullscreen','-slowboot',$Bin) -PassThru
  Write-Host "booted pid $($p.Id), waiting ${BootWait}s"
  Start-Sleep -Seconds $BootWait
} else {
  Write-Host "attaching to running pid $($alive[0].Id)"
}

$p2 = Get-Process -Name pcsx2-qt -ErrorAction SilentlyContinue | Select-Object -First 1
if ($p2) {
  $sig = '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
  Add-Type -MemberDefinition $sig -Name W -Namespace N -PassThru | Out-Null
  [N.W]::SetForegroundWindow($p2.MainWindowHandle) | Out-Null
  Write-Host "focused: $($p2.MainWindowTitle)"
}

if ($Keys) {
  foreach ($k in $Keys.Split(',')) {
    $k = $k.Trim()
    if (-not $k) { continue }
    if ($k -like 'wait:*') { Start-Sleep -Seconds ([int]$k.Split(':')[1]); continue }
    if ($k -eq 'shot') { Grab $Shot; continue }
    [System.Windows.Forms.SendKeys]::SendWait($k)
    Start-Sleep -Milliseconds 250
  }
  Start-Sleep -Seconds $StepWait
}
Grab $Shot
