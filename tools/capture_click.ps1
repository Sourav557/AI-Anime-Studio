Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class M { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h,int x,int y,int w,int ht,bool r);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
[DllImport("user32.dll")] public static extern void mouse_event(uint f,uint dx,uint dy,uint d,UIntPtr e);
public struct RECT { public int Left,Top,Right,Bottom; } }
"@
$env:ANIME_DATA_DIR='E:\Anime AI Studio Data'; $env:ANIME_SKIP_LOCK='1'
$exe='E:\Anime AI Studio Builds\AssembleCore131\AnimeAIStudioFull.exe'
$p=Start-Process $exe -ArgumentList '"E:\Anime AI Studio 1\Untitled Project.json"' -PassThru
for($i=0;$i -lt 80 -and $p.MainWindowHandle -eq 0;$i++){Start-Sleep -Milliseconds 500;$p.Refresh()}
Start-Sleep -Seconds 30
$h=$p.MainWindowHandle; [M]::SetForegroundWindow($h)|Out-Null; [M]::MoveWindow($h,10,10,1280,800,$true)|Out-Null
Start-Sleep -Seconds 2
$r=New-Object M+RECT; [M]::GetWindowRect($h,[ref]$r)|Out-Null
[M]::SetCursorPos($r.Left+75,$r.Top+330)|Out-Null
[M]::mouse_event(0x0002,0,0,0,[UIntPtr]::Zero); [M]::mouse_event(0x0004,0,0,0,[UIntPtr]::Zero)
Start-Sleep -Seconds 12
$r2=New-Object M+RECT; [M]::GetWindowRect($h,[ref]$r2)|Out-Null
$bmp=New-Object System.Drawing.Bitmap ($r2.Right-$r2.Left),($r2.Bottom-$r2.Top)
$g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($r2.Left,$r2.Top,0,0,$bmp.Size)
$bmp.Save('E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_assemble_v131.png',[System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose();$bmp.Dispose()
'clicked'



