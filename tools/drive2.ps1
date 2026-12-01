param(
  [string]$Bin = 'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\RR_obstacles.bin',
  [int]$BootWait = 30,
  [string]$OutDir = 'C:\Users\renoa\dev\Projects\Fun Project Modding\02_derived\shots'
)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$sig = '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
Add-Type -MemberDefinition $sig -Name W -Namespace N -PassThru | Out-Null

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
function Grab([int]$i, [string]$tag) {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
  $p = Join-Path $OutDir ('{0:d2}_{1}.png' -f $i, $tag)
  $bmp.Save($p, [System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose()
  Write-Host "  shot $p"
}
function Focus() {
  $q = Get-Process -Name pcsx2-qt -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($q) { [N.W]::SetForegroundWindow($q.MainWindowHandle) | Out-Null; return $q }
  return $null
}
function Tap([string]$k, [int]$n = 1, [int]$gap = 400) {
  for ($i = 0; $i -lt $n; $i++) {
    [System.Windows.Forms.SendKeys]::SendWait($k)
    Start-Sleep -Milliseconds $gap
  }
}

Get-Process -Name pcsx2-qt -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force }
Start-Sleep -Seconds 2
$exe = 'C:\Program Files\PCSX2\pcsx2-qt.exe'
$proc = Start-Process -FilePath $exe -ArgumentList @('-fullscreen','-slowboot',$Bin) -PassThru
Write-Host "pid $($proc.Id); waiting ${BootWait}s for the language screen"
Start-Sleep -Seconds $BootWait
Focus | Out-Null

# 1: language list. Enter selects the highlighted entry.
Grab 1 'language'
Tap '{ENTER}' 1 2500
Grab 2 'after_enter'

# 2: press Cross (K) a few times to get past intro/menu prompts
Tap 'k' 2 1200
Grab 3 'cross'

# 3: navigate menus: Down then Cross
Tap '{DOWN}' 2 500
Tap 'k' 1 2000
Grab 4 'menu'

Tap 'k' 1 2000
Grab 5 'menu2'
Tap 'k' 1 2500
Grab 6 'menu3'
Tap 'k' 1 3000
Grab 7 'menu4'

Get-Process -Name pcsx2-qt -ErrorAction SilentlyContinue | Select-Object Id, MainWindowTitle | Format-Table
