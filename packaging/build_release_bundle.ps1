param(
    [string]$Version = "1.1.0",
    [string]$Output = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Output) {
    $Output = Join-Path $root "dist\release\AnimeAIStudioAssembleCore-$Version-release-bundle.zip"
}
$stage = Join-Path $root "dist\release\bundle_stage"
if (Test-Path -LiteralPath $stage) {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $stage | Out-Null

$files = @(
    "dist\installer\AnimeAIStudioAssembleCore-Setup-$Version.exe",
    "dist\AnimeAIStudioAssembleCore-$Version-portable.zip",
    "dist\SHA256SUMS.txt",
    "dist\release\release_manifest.json",
    "dist\release\release_manifest.sig",
    "dist\release\release_gate.json",
    "dist\release\project_4k_report.json",
    "dist\release\corpus_report.json",
    "dist\release\soak_report.json",
    "dist\release\clean_vm_report.json",
    "dist\public\public_sign_report.json",
    "dist\release\agent_benchmark.json",
    "dist\release\agent_benchmark_real.json",
    "dist\release\agent_benchmark_real_webtoon.json",
    "dist\release\agent_benchmark_deepseek.json",
    "dist\release\agent_benchmark_deepseek_vision.json",
    "dist\release\agent_benchmark_deepseek_heuristic.json",
    "dist\release\agent_benchmark_gemini.json",
    "dist\release\agent_benchmark_gemini_varied.json",
    "dist\release\agent_benchmark_varied.json",
    "docs\EULA.md",
    "docs\PRIVACY.md",
    "docs\LICENSES.md",
    "docs\SBOM.md",
    "docs\RELEASE_READINESS.md",
    "docs\RELEASE_VERIFICATION.md",
    "docs\PRODUCT_GAP_AUDIT_2026.md"
)
foreach ($relative in $files) {
    $source = Join-Path $root $relative
    if (-not (Test-Path -LiteralPath $source)) {
        throw "Missing bundle file: $relative"
    }
    Copy-Item -LiteralPath $source -Destination $stage
}

$notes = @"
Anime AI Studio - Assemble Core $Version

Installer: AnimeAIStudioAssembleCore-Setup-$Version.exe
Portable:  AnimeAIStudioAssembleCore-$Version-portable.zip

The installer and executable are signed with a self-signed development
certificate. Windows SmartScreen will still warn until a public CA certificate
is used.

See RELEASE_READINESS.md and PRODUCT_GAP_AUDIT_2026.md for verified scope and
known limitations. Release gate reports are included.
"@
Set-Content -LiteralPath (Join-Path $stage "RELEASE_NOTES.txt") -Value $notes -Encoding UTF8

Remove-Item -LiteralPath $Output -Force -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $Output -CompressionLevel Optimal
Remove-Item -LiteralPath $stage -Recurse -Force
$hash = (Get-FileHash -LiteralPath $Output -Algorithm SHA256).Hash.ToLower()
Write-Host "Bundle: $Output"
Write-Host "SHA256: $hash"
