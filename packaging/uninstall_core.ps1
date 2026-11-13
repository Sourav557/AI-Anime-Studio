param(
    [string]$InstallDir = ""
)

$ErrorActionPreference = "Stop"
$AppName = "Anime AI Studio"
$ProductName = "Anime AI Studio Assemble Core"

if (-not $InstallDir) {
    $InstallDir = Join-Path $env:LOCALAPPDATA "$AppName\AssembleCore"
}

$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\$AppName"
$shortcut = Join-Path $startMenu "$ProductName.lnk"
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "$ProductName.lnk"

$processes = Get-Process -Name "AnimeAIStudioAssembleCore" `
    -ErrorAction SilentlyContinue
if ($processes) {
    $processes | Stop-Process -Force -ErrorAction SilentlyContinue
    $processes | Wait-Process -Timeout 10 -ErrorAction SilentlyContinue
}
Start-Sleep -Milliseconds 500

Remove-Item -LiteralPath $shortcut -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $desktopShortcut -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $startMenu -Recurse -Force -ErrorAction SilentlyContinue
for ($attempt = 1; $attempt -le 3; $attempt++) {
    try {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction Stop
        break
    } catch {
        Start-Sleep -Seconds 1
        if ($attempt -eq 3) { throw }
    }
}

Write-Host "Uninstalled $ProductName from $InstallDir"
