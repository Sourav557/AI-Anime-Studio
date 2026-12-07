Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr hWnd,int x,int y,int w,int h,bool repaint);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd,out RECT rect);
  public struct RECT { public int Left,Top,Right,Bottom; }
}
"@
function Capture($process,$path) {
  for($i=0;$i -lt 60 -and $process.MainWindowHandle -eq 0;$i++){Start-Sleep -Milliseconds 500;$process.Refresh()}
  $h=$process.MainWindowHandle
  if($h -eq 0){ throw "no window" }
  [Win32]::SetForegroundWindow($h) | Out-Null
  [Win32]::MoveWindow($h,20,20,1280,800,$true) | Out-Null
  Start-Sleep -Seconds 3
  $r=New-Object Win32+RECT
  [Win32]::GetWindowRect($h,[ref]$r) | Out-Null
  $bmp=New-Object System.Drawing.Bitmap ($r.Right-$r.Left),($r.Bottom-$r.Top)
  $g=[System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($r.Left,$r.Top,0,0,$bmp.Size)
  $bmp.Save($path,[System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose();$bmp.Dispose()
}
$env:ANIME_DATA_DIR='E:\Anime AI Studio Data'
$env:ANIME_SKIP_LOCK='1'
$exe='E:\Anime AI Studio Builds\AssembleCore125\AnimeAIStudioFull.exe'
$home=Start-Process $exe -PassThru
Start-Sleep -Seconds 18
Capture $home 'E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_home_v125.png'
$home.CloseMainWindow() | Out-Null; Start-Sleep -Seconds 2
if(!$home.HasExited){$home.Kill()}
$editor=Start-Process $exe -ArgumentList '"E:\Anime AI Studio 1\Untitled Project.json"' -PassThru
Start-Sleep -Seconds 30
Capture $editor 'E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_edit_v125.png'
$editor.CloseMainWindow() | Out-Null
'captured'
