param(
    [string]$Output = "dist\support_bundle.zip"
)

$ErrorActionPreference = "Stop"
$temp = Join-Path $env:TEMP ("anime_support_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $temp -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $temp "logs") -Force | Out-Null

if (Test-Path "logs") {
    Get-ChildItem "logs" -Filter *.log -ErrorAction SilentlyContinue |
        Copy-Item -Destination (Join-Path $temp "logs") -Force
}
$telemetry = Join-Path $HOME ".anime_ai_studio\telemetry.json"
if (Test-Path $telemetry) {
    Copy-Item $telemetry (Join-Path $temp "telemetry.json") -Force
}
"Anime AI Studio support bundle" | Set-Content (Join-Path $temp "README.txt")
"Generated: $(Get-Date -Format o)" | Add-Content (Join-Path $temp "README.txt")
"OS: $([System.Environment]::OSVersion.VersionString)" | Add-Content (Join-Path $temp "README.txt")
"Python: $((Get-Command python -ErrorAction SilentlyContinue).Source)" | Add-Content (Join-Path $temp "README.txt")
"Commit: $((git rev-parse --short HEAD).Trim())" | Add-Content (Join-Path $temp "README.txt")
"Telemetry is opt-in and local-only. No media or project files are included." | Add-Content (Join-Path $temp "README.txt")

if (Test-Path $Output) { Remove-Item $Output -Force }
Compress-Archive -Path (Join-Path $temp "*") -DestinationPath $Output
Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Support bundle: $Output"
