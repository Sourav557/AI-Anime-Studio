param(
    [string]$Python = "",
    [switch]$SkipTests,
    [switch]$SkipVerify,
    [switch]$SkipSoak,
    [switch]$LongSoak,
    [int]$SoakMinutes = 10,
    [string]$Corpus = "",
    [int]$CorpusMinutes = 60,
    [int]$Project4K = 0,
    [switch]$Project4KRender
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Python) {
    $Python = Join-Path $root "venv\Scripts\python.exe"
}
if (-not (Test-Path $Python)) {
    Write-Error "Python not found: $Python"
}
Set-Location $root

$steps = @()
$failed = $false

function Invoke-GateStep {
    param([string]$Name, [scriptblock]$Body)
    $started = Get-Date
    Write-Host ""
    Write-Host "== $Name ==" -ForegroundColor Cyan
    try {
        & $Body
        if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) {
            throw "$Name exited with $LASTEXITCODE"
        }
        $script:steps += [ordered]@{
            name = $Name
            status = "PASS"
            seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
        }
        Write-Host "PASS $Name" -ForegroundColor Green
    } catch {
        $script:failed = $true
        $script:steps += [ordered]@{
            name = $Name
            status = "FAIL"
            seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            error = "$_"
        }
        Write-Host "FAIL $Name - $_" -ForegroundColor Red
    }
}

if (-not $SkipTests) {
    Invoke-GateStep "Compile" {
        & $Python -m compileall -q core ui main.py assemble_core.py
    }
    Invoke-GateStep "Workflow tests" {
        & $Python -m pytest -q --no-header -p no:cacheprovider tests/test_editor_shell.py tests/test_editor_sequences.py tests/test_editor_source_edit.py tests/test_editor_export_presets.py tests/test_editor_scale.py
    }
    Invoke-GateStep "Core tests" {
        & $Python -m pytest -q --no-header -p no:cacheprovider tests/test_editor_keyframes.py tests/test_editor_multicam.py tests/test_editor_stream.py tests/test_editor_tracking.py tests/test_editor_color_audio.py
    }
}

if (-not $SkipSoak) {
    Invoke-GateStep "Real-media soak" {
        if ($LongSoak) {
            & $Python tools\soak_harness.py --full --long --long-minutes $SoakMinutes --cycles 3
        } else {
            & $Python tools\soak_harness.py --full --cycles 3
        }
    }
    if ($Corpus) {
        Invoke-GateStep "Corpus soak" {
            & $Python tools\soak_harness.py --full --corpus $Corpus --corpus-minutes $CorpusMinutes --cycles 1 --report dist\release\corpus_report.json
        }
    }
    if ($Project4K -gt 0) {
        Invoke-GateStep "4K project soak" {
            $render = ""
            if ($Project4KRender) { $render = "--project-4k-render" }
            & $Python tools\soak_harness.py --full --project-4k-minutes $Project4K --cycles 1 $render --report dist\release\project_4k_report.json
        }
    }
}

if (-not $SkipVerify) {
    Invoke-GateStep "Release verification" {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "verify_release.ps1")
    }
}

$report = [ordered]@{
    generated = (Get-Date).ToString("o")
    milestone = "trusted-beta"
    status = if ($failed) { "FAIL" } else { "PASS" }
    steps = $steps
}
$reportDir = Join-Path $root "dist\release"
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null
$report | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $reportDir "release_gate.json") -Encoding UTF8
Write-Host ""
Write-Host "Gate report: dist\release\release_gate.json"
if ($failed) { exit 1 }
Write-Host "RELEASE GATE PASSED" -ForegroundColor Green
