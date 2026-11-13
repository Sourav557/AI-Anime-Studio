# Clean editor build for Windows.
# Run from the repository root with any Python 3.12 launcher.
param(
    [string]$Python = "py -3.12",
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$venv = Join-Path $root ".venv-build"

$parts = $Python -split " "
$exe = $parts[0]
$pre = @($parts | Select-Object -Skip 1)

if (-not (Test-Path $venv)) {
    & $exe @pre -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Clean environment creation failed" }
}
$python = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Clean environment creation failed: $python"
}

& $python -m pip install --upgrade pip
& $python -m pip install --require-hashes -r requirements-build.lock
if ($LASTEXITCODE -ne 0) { throw "Dependency install failed" }

if (-not $SkipTests) {
    # Core editor build intentionally does not import the full AI app. Shell
    # tests require requirements.txt and run in the separate full-app CI job.
    & $python -m pytest -q tests/test_editor_model.py tests/test_editor_render.py `
        tests/test_editor_golden.py tests/test_crash_reporting.py `
        tests/test_editor_performance.py tests/test_editor_relink.py `
        tests/test_telemetry.py
    if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
}

& $python -m PyInstaller --noconfirm --clean packaging\assemble_core.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$artifact = "dist\AnimeAIStudioAssembleCore\AnimeAIStudioAssembleCore.exe"
if (-not (Test-Path $artifact)) { throw "Missing build output: $artifact" }
$hash = (Get-FileHash $artifact -Algorithm SHA256).Hash.ToLower()
"$hash  $artifact" | Set-Content "dist\AnimeAIStudioAssembleCore.sha256"

Write-Host "Clean build complete: $artifact"
Write-Host "SHA256: $hash"
