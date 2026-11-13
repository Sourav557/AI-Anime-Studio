param(
    [string]$Setup = "dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe",
    [string]$Portable = "dist\AnimeAIStudioAssembleCore-1.1.0-portable.zip",
    [string]$Installed = "$env:LOCALAPPDATA\Programs\Anime AI Studio\AssembleCore"
)

$ErrorActionPreference = "Stop"
$failures = New-Object System.Collections.Generic.List[string]
$checks = New-Object System.Collections.Generic.List[string]

function Check($name, $condition, $detail) {
    if ($condition) {
        $checks.Add("PASS  $name  $detail")
    } else {
        $failures.Add("FAIL  $name  $detail")
    }
}

if (-not (Test-Path $Setup)) { throw "Setup not found: $Setup" }
if (-not (Test-Path $Portable)) { throw "Portable ZIP not found: $Portable" }
if (-not (Test-Path $Installed)) { throw "Installed folder not found: $Installed" }

$setupSig = Get-AuthenticodeSignature $Setup
Check "Setup signature" ($setupSig.Status -eq "Valid") $setupSig.Status

$sumsPath = Join-Path (Split-Path $Portable) "SHA256SUMS.txt"
$expectedHash = $null
if (Test-Path $sumsPath) {
    $line = Get-Content $sumsPath | Select-Object -First 1
    if ($line -match '([0-9a-fA-F]{64})') { $expectedHash = $Matches[1].ToLower() }
}
$actualHash = (Get-FileHash $Portable -Algorithm SHA256).Hash.ToLower()
Check "Portable checksum" ($expectedHash -and $actualHash -eq $expectedHash) $actualHash

$appExe = Join-Path $Installed "AnimeAIStudioAssembleCore.exe"
Check "Installed executable" (Test-Path $appExe) $appExe
if (Test-Path $appExe) {
    $appSig = Get-AuthenticodeSignature $appExe
    Check "Installed signature" ($appSig.Status -eq "Valid") $appSig.Status
}
$ffmpeg = Join-Path $Installed "_internal\ffmpeg\ffmpeg.exe"
$ffprobe = Join-Path $Installed "_internal\ffmpeg\ffprobe.exe"
Check "Bundled ffmpeg" (Test-Path $ffmpeg) $ffmpeg
Check "Bundled ffprobe" (Test-Path $ffprobe) $ffprobe

# Launch through WMI so the verifier cannot block on shell integration.
$created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "`"$appExe`""
}
if ($created.ReturnValue -ne 0) {
    $failures.Add("FAIL  Launch  WMI return $($created.ReturnValue)")
} else {
    $pidValue = [int]$created.ProcessId
    Start-Sleep -Seconds 6
    $process = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
    $healthy = $process -and -not $process.HasExited -and $process.MainWindowHandle -ne 0
    Check "Launch smoke test" $healthy "PID $pidValue"
    if ($process) {
        $process | Stop-Process -Force -ErrorAction SilentlyContinue
    }
}

$checks | ForEach-Object { Write-Host $_ }
$failures | ForEach-Object { Write-Host $_ -ForegroundColor Red }
if ($failures.Count -gt 0) {
    Write-Host "RELEASE VERIFICATION FAILED ($($failures.Count))" -ForegroundColor Red
    exit 1
}
Write-Host "RELEASE VERIFICATION PASSED ($($checks.Count) checks)" -ForegroundColor Green
