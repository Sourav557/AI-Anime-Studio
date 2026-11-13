param(
    [string]$InstallDir = "$env:LOCALAPPDATA\Programs\Anime AI Studio\AssembleCore"
)

$ErrorActionPreference = "Stop"
$backup = "$InstallDir.backup"
if (-not (Test-Path $backup)) { throw "No rollback backup found at $backup" }
Get-Process -Name "AnimeAIStudioAssembleCore" -ErrorAction SilentlyContinue |
    Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
if (Test-Path $InstallDir) {
    Remove-Item $InstallDir -Recurse -Force
}
Copy-Item $backup $InstallDir -Recurse -Force
Write-Host "Rolled back to: $InstallDir"
