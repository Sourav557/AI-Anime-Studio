# Build the Anime AI Studio Windows distribution.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment not found at $python"
}

& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is not installed. Run: $python -m pip install pyinstaller"
}

& $python -m PyInstaller --noconfirm --clean packaging\anime_ai_studio.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

Write-Host ""
Write-Host "Build complete: dist\AnimeAIStudio\AnimeAIStudio.exe"
Write-Host "Next: run packaging\release_checklist.md and sign the executable."
