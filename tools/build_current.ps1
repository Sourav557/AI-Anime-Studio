# Build one installable app, rotate one rollback, never create version-per-folder copies.
param(
    [string]$Root = "E:\Anime AI Studio 1",
    [string]$Builds = "E:\Anime AI Studio Builds"
)
$ErrorActionPreference = "Stop"
$python = Join-Path $Root "venv\Scripts\python.exe"
$spec = Join-Path $Root "packaging\anime_ai_studio_full.spec"
$dist = Join-Path $Root "dist\AnimeAIStudioFull"
$current = Join-Path $Builds "current"
$previous = Join-Path $Builds "previous"

Push-Location $Root
try {
    & $python -m PyInstaller $spec --noconfirm --clean
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

    if (Test-Path $previous) { Remove-Item $previous -Recurse -Force }
    if (Test-Path $current) { Move-Item $current $previous }
    Copy-Item $dist $current -Recurse -Force
    Copy-Item (Join-Path $current "_internal\engine\anime_engine.dll") `
              (Join-Path $current "_internal\anime_engine.dll") -Force

    $launcher = Join-Path $Builds "Launch Anime AI Studio.cmd"
    @"
@echo off
set ANIME_DATA_DIR=E:\Anime AI Studio Data
start "" "$current\AnimeAIStudioFull.exe" %*
"@ | Set-Content $launcher -Encoding ASCII
    Write-Host "Installed current build. Previous kept as rollback."
}
finally {
    Pop-Location
}
