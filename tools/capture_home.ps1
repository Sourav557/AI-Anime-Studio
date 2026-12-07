Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class H { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h,int x,int y,int w,int ht,bool r);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
[DllImport("user32.dll")] public static extern void mouse_event(uint f,uint dx,uint dy,uint d,UIntPtr e);
public struct RECT { public int Left,Top,Right,Bottom; } }
"@
function Grab($h,$path){$r=New-Object H+RECT;[H]::GetWindowRect($h,[ref]$r)|Out-Null;$b=New-Object System.Drawing.Bitmap ($r.Right-$r.Left),($r.Bottom-$r.Top);$g=[System.Drawing.Graphics]::FromImage($b);$g.CopyFromScreen($r.Left,$r.Top,0,0,$b.Size);$b.Save($path,[System.Drawing.Imaging.ImageFormat]::Png);$g.Dispose();$b.Dispose()}
$env:ANIME_DATA_DIR='E:\Anime AI Studio Data'; $env:ANIME_SKIP_LOCK='1'
$exe='E:\Anime AI Studio Builds\AssembleCore140\AnimeAIStudioFull.exe'
$p=Start-Process $exe -PassThru
for($i=0;$i -lt 100 -and $p.MainWindowHandle -eq 0;$i++){Start-Sleep -Milliseconds 500;$p.Refresh()}
Start-Sleep -Seconds 12
$h=$p.MainWindowHandle; [H]::SetForegroundWindow($h)|Out-Null; [H]::MoveWindow($h,10,10,1280,800,$true)|Out-Null; Start-Sleep -Seconds 2
Grab $h 'E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_home_v140.png'
$r=New-Object H+RECT;[H]::GetWindowRect($h,[ref]$r)|Out-Null
# New Project button is around (255, 460) in the 1280x800 client
[H]::SetCursorPos($r.Left+150,$r.Top+363)|Out-Null
[H]::mouse_event(0x0002,0,0,0,[UIntPtr]::Zero);[H]::mouse_event(0x0004,0,0,0,[UIntPtr]::Zero)
Start-Sleep -Seconds 3
Grab $h 'E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_new_project_v140.png'
'captured'









