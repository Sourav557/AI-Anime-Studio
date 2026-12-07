Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h,int x,int y,int w,int ht,bool r);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
public struct RECT { public int Left,Top,Right,Bottom; } }
"@
$env:ANIME_DATA_DIR='E:\Anime AI Studio Data'; $env:ANIME_SKIP_LOCK='1'
$exe='E:\Anime AI Studio Builds\AssembleCore128\AnimeAIStudioFull.exe'
$p=Start-Process $exe -ArgumentList '"E:\Anime AI Studio 1\Untitled Project.json"' -PassThru
for($i=0;$i -lt 80 -and $p.MainWindowHandle -eq 0;$i++){Start-Sleep -Milliseconds 500;$p.Refresh()}
Start-Sleep -Seconds 20
[W]::SetForegroundWindow($p.MainWindowHandle)|Out-Null
[W]::MoveWindow($p.MainWindowHandle,10,10,1280,800,$true)|Out-Null
Start-Sleep -Seconds 2
$sh=New-Object -ComObject WScript.Shell
$sh.SendKeys('^8')
Start-Sleep -Seconds 8
$r=New-Object W+RECT; [W]::GetWindowRect($p.MainWindowHandle,[ref]$r)|Out-Null
$bmp=New-Object System.Drawing.Bitmap ($r.Right-$r.Left),($r.Bottom-$r.Top)
$g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($r.Left,$r.Top,0,0,$bmp.Size)
$bmp.Save('E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_assemble_v128.png',[System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose();$bmp.Dispose()
'edited'



