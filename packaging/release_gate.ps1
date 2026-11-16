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

function Invoke-GateCommand {
    param(
        [string]$Name,
        [string]$File,
        [string[]]$Arguments,
        [int]$TimeoutSeconds = 300
    )
    $started = Get-Date
    Write-Host ""
    Write-Host "== $Name ==" -ForegroundColor Cyan
    $payload = @{
        File = $File
        Arguments = $Arguments
        Root = $root
    }
    $job = Start-Job -ScriptBlock {
        param($Payload)
        Set-Location $Payload.Root
        try {
            $output = & $Payload.File @($Payload.Arguments) 2>&1 | Out-String
            $code = $LASTEXITCODE
            if ($null -eq $code) { $code = 0 }
        } catch {
            $output = "$_"
            $code = 1
        }
        [pscustomobject]@{ output = $output; code = $code } |
            ConvertTo-Json -Compress
    } -ArgumentList $payload

    $completed = Wait-Job $job -Timeout $TimeoutSeconds
    if (-not $completed) {
        Stop-Job $job -ErrorAction SilentlyContinue
        Remove-Job $job -Force -ErrorAction SilentlyContinue
        $script:failed = $true
        $script:steps += [ordered]@{
            name = $Name
            status = "TIMEOUT"
            seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            timeout_seconds = $TimeoutSeconds
        }
        Write-Host "TIMEOUT $Name after $TimeoutSeconds s" -ForegroundColor Red
        return
    }

    $raw = Receive-Job $job | Out-String
    Remove-Job $job -Force -ErrorAction SilentlyContinue
    try {
        $result = $raw.Trim() | ConvertFrom-Json
    } catch {
        $script:failed = $true
        $script:steps += [ordered]@{
            name = $Name
            status = "FAIL"
            seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            error = "unparseable output: $($raw.Trim())"
        }
        Write-Host "FAIL $Name - unparseable output" -ForegroundColor Red
        return
    }
    if ($result.output) {
        Write-Host $result.output.TrimEnd()
    }
    if ($result.code -ne 0) {
        $script:failed = $true
        $script:steps += [ordered]@{
            name = $Name
            status = "FAIL"
            seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            exit_code = $result.code
        }
        Write-Host "FAIL $Name - exit $($result.code)" -ForegroundColor Red
        return
    }
    $script:steps += [ordered]@{
        name = $Name
        status = "PASS"
        seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
    }
    Write-Host "PASS $Name" -ForegroundColor Green
}

if (-not $SkipTests) {
    Invoke-GateCommand "Compile" $Python @(
        "-m", "compileall", "-q", "core", "ui", "main.py",
        "assemble_core.py") 120

    $workflowFiles = @(
        "tests/test_editor_shell.py",
        "tests/test_editor_sequences.py",
        "tests/test_editor_source_edit.py",
        "tests/test_editor_export_presets.py",
        "tests/test_editor_scale.py"
    )
    foreach ($file in $workflowFiles) {
        Invoke-GateCommand "Workflow test $file" $Python @(
            "-m", "pytest", "-q", "--no-header",
            "-p", "no:cacheprovider", $file) 300
    }

    $coreFiles = @(
        "tests/test_editor_keyframes.py",
        "tests/test_editor_multicam.py",
        "tests/test_editor_stream.py",
        "tests/test_editor_tracking.py",
        "tests/test_editor_color_audio.py"
    )
    foreach ($file in $coreFiles) {
        Invoke-GateCommand "Core test $file" $Python @(
            "-m", "pytest", "-q", "--no-header",
            "-p", "no:cacheprovider", $file) 300
    }
}

if (-not $SkipSoak) {
    $soakArgs = @("tools\soak_harness.py", "--full")
    if ($LongSoak) {
        $soakArgs += @(
            "--long", "--long-minutes", "$SoakMinutes", "--cycles", "3")
    } else {
        $soakArgs += @("--cycles", "3")
    }
    Invoke-GateCommand "Real-media soak" $Python $soakArgs 3600

    if ($Corpus) {
        Invoke-GateCommand "Corpus soak" $Python @(
            "tools\soak_harness.py", "--full",
            "--corpus", $Corpus,
            "--corpus-minutes", "$CorpusMinutes",
            "--cycles", "1",
            "--report", "dist\release\corpus_report.json") 3600
    }
    if ($Project4K -gt 0) {
        $projectArgs = @(
            "tools\soak_harness.py", "--full",
            "--project-4k-minutes", "$Project4K",
            "--cycles", "1",
            "--report", "dist\release\project_4k_report.json")
        if ($Project4KRender) {
            $projectArgs += "--project-4k-render"
        }
        Invoke-GateCommand "4K project soak" $Python $projectArgs 3600
    }
}

if (-not $SkipVerify) {
    Invoke-GateCommand "Release verification" "powershell" @(
        "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", (Join-Path $PSScriptRoot "verify_release.ps1")) 180
}

$report = [ordered]@{
    generated = (Get-Date).ToString("o")
    milestone = "trusted-beta"
    status = if ($failed) { "FAIL" } else { "PASS" }
    steps = $steps
}
$reportDir = Join-Path $root "dist\release"
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null
$report | ConvertTo-Json -Depth 5 |
    Set-Content (Join-Path $reportDir "release_gate.json") -Encoding UTF8
Write-Host ""
Write-Host "Gate report: dist\release\release_gate.json"
if ($failed) { exit 1 }
Write-Host "RELEASE GATE PASSED" -ForegroundColor Green
