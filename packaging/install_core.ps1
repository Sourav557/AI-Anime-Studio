param(
    [string]$SourceZip = "",
    [string]$InstallDir = "",
    [switch]$DesktopShortcut
)

$ErrorActionPreference = "Stop"
$AppName = "Anime AI Studio"
$ProductName = "Anime AI Studio Assemble Core"
$ExeName = "AnimeAIStudioAssembleCore.exe"
$ExpectedHash = "980369d6a364d988e268d2be8ba9da364eafd63698fbab642a5420e25b5815c7"

if (-not $SourceZip) {
    $SourceZip = Join-Path $PSScriptRoot "AnimeAIStudioAssembleCore-1.1.0-portable.zip"
}
if (-not (Test-Path -LiteralPath $SourceZip)) {
    throw "Release ZIP not found: $SourceZip"
}
if (-not $InstallDir) {
    $InstallDir = Join-Path $env:LOCALAPPDATA "$AppName\AssembleCore"
}

$hash = (Get-FileHash -LiteralPath $SourceZip -Algorithm SHA256).Hash.ToLower()
if ($hash -ne $ExpectedHash) {
    throw "SHA256 mismatch for $SourceZip`nExpected: $ExpectedHash`nActual:   $hash"
}

$temp = Join-Path $env:TEMP ("anime_ai_studio_install_" + [guid]::NewGuid().ToString("N"))
try {
    Expand-Archive -LiteralPath $SourceZip -DestinationPath $temp
    $sourceExe = Join-Path $temp $ExeName
    if (-not (Test-Path -LiteralPath $sourceExe)) {
        throw "The release ZIP does not contain $ExeName"
    }
    if (Test-Path -LiteralPath $InstallDir) {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force
    }
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    Copy-Item -Path (Join-Path $temp "*") -Destination $InstallDir -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "uninstall_core.ps1") `
        -Destination (Join-Path $InstallDir "uninstall_core.ps1") -Force
}
finally {
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}

$exe = Join-Path $InstallDir $ExeName
$shell = New-Object -ComObject WScript.Shell

$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\$AppName"
New-Item -ItemType Directory -Path $startMenu -Force | Out-Null
$shortcut = $shell.CreateShortcut((Join-Path $startMenu "$ProductName.lnk"))
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $InstallDir
$shortcut.Description = $ProductName
$shortcut.Save()

if ($DesktopShortcut) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $desktopShortcut = $shell.CreateShortcut((Join-Path $desktop "$ProductName.lnk"))
    $desktopShortcut.TargetPath = $exe
    $desktopShortcut.WorkingDirectory = $InstallDir
    $desktopShortcut.Description = $ProductName
    $desktopShortcut.Save()
}

Write-Host "Installed: $exe"
Write-Host "Start Menu: $startMenu"
Write-Host "Launch it from the Start Menu shortcut."






















































































