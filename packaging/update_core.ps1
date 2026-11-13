param(
    [string]$Manifest = "dist\release\release_manifest.json",
    [string]$Signature = "dist\release\release_manifest.sig",
    [string]$PublicKey = "packaging\release_public.xml",
    [string]$Setup = "dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe",
    [string]$InstallDir = "$env:LOCALAPPDATA\Programs\Anime AI Studio\AssembleCore"
)

$ErrorActionPreference = "Stop"
$verify = Join-Path $PSScriptRoot "verify_release_manifest.ps1"
& $verify -Manifest $Manifest -Signature $Signature -PublicKey $PublicKey

$data = Get-Content $Manifest -Raw | ConvertFrom-Json
$installer = $data.artifacts | Where-Object kind -eq "installer" | Select-Object -First 1
$hash = (Get-FileHash $Setup -Algorithm SHA256).Hash.ToLower()
if ($hash -ne $installer.sha256) { throw "Installer hash does not match manifest" }

Get-Process -Name "AnimeAIStudioAssembleCore" -ErrorAction SilentlyContinue |
    Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500

$backup = "$InstallDir.backup"
if (Test-Path $backup) { Remove-Item $backup -Recurse -Force }
if (Test-Path $InstallDir) {
    Copy-Item $InstallDir $backup -Recurse -Force
}

# Install from a short path; the workspace path with spaces previously caused
# Setup launch failures on this host.
$tempDir = Join-Path $env:TEMP "anime_update"
New-Item -ItemType Directory -Path $tempDir -Force | Out-Null
$tempSetup = Join-Path $tempDir "setup.exe"
Copy-Item $Setup $tempSetup -Force

$process = Start-Process -FilePath $tempSetup -ArgumentList @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOICONS", "/NORUN",
    "/DIR=$InstallDir"
) -Wait -PassThru
if ($process.ExitCode -ne 0) {
    if (Test-Path $backup) {
        Remove-Item $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
        Copy-Item $backup $InstallDir -Recurse -Force
    }
    throw "Installer failed with exit code $($process.ExitCode); backup restored"
}

Write-Host "Update installed: $InstallDir"
Write-Host "Backup retained at: $backup"
Write-Host "Rollback: powershell -File packaging\rollback_core.ps1"
