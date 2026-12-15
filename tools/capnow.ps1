Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class C { [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); public struct RECT { public int Left,Top,Right,Bottom; } }
"@
$p=Get-Process -Id 62632; [C]::SetForegroundWindow($p.MainWindowHandle)|Out-Null; Start-Sleep -Seconds 2
$r=New-Object C+RECT; [C]::GetWindowRect($p.MainWindowHandle,[ref]$r)|Out-Null
$bmp=New-Object System.Drawing.Bitmap ($r.Right-$r.Left),($r.Bottom-$r.Top); $g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($r.Left,$r.Top,0,0,$bmp.Size); $bmp.Save('E:\Anime AI Studio 1\docs\screenshots\ui_audit\installed_v131_ctrl8.png',[System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose();$bmp.Dispose()
