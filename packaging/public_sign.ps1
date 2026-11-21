param(
    [string]$PfxPath = "",
    [string]$PfxPassword = "",
    [string]$TimestampServer = "http://timestamp.digicert.com",
    [switch]$AllowSelfSigned,
    [switch]$SkipBuild,
    [string]$OutputDir = "dist\public"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$exe = Join-Path $root "dist\AnimeAIStudioAssembleCore\AnimeAIStudioAssembleCore.exe"
$setup = Join-Path $root "dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe"
foreach ($path in @($exe, $setup)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing build artifact: $path"
    }
}

$cert = $null
if ($PfxPath) {
    if (-not (Test-Path -LiteralPath $PfxPath)) {
        throw "PFX not found: $PfxPath"
    }
    $secure = ConvertTo-SecureString $PfxPassword -AsPlainText -Force
    $cert = Get-PfxCertificate -FilePath $PfxPath -Password $secure
} else {
    if (-not $AllowSelfSigned) {
        throw "A public code-signing PFX is required. Pass -PfxPath/-PfxPassword, or -AllowSelfSigned for a private-beta test."
    }
    $cert = Get-ChildItem Cert:\CurrentUser\My |
        Where-Object Subject -Like 'CN=Anime AI Studio Development*' |
        Select-Object -First 1
}
if (-not $cert) {
    throw "No signing certificate found."
}

$subject = $cert.Subject
if ($subject -like '*Development*' -and -not $AllowSelfSigned) {
    throw "Refusing to label a development certificate as public."
}

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

if (-not $SkipBuild) {
    Write-Host "Signing application executable before packaging"
    Set-AuthenticodeSignature `
        -FilePath $exe -Certificate $cert `
        -HashAlgorithm SHA256 -TimestampServer $TimestampServer | Out-Null
    $iscc = Join-Path $root "packaging\tools\innosetup\app\ISCC.exe"
    & $iscc (Join-Path $root "packaging\assemble_core.iss") | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup failed with exit code $LASTEXITCODE"
    }
}

Write-Host "Signing installer"
Set-AuthenticodeSignature `
    -FilePath $setup -Certificate $cert `
    -HashAlgorithm SHA256 -TimestampServer $TimestampServer | Out-Null

$results = @()
foreach ($source in @($exe, $setup)) {
    $target = Join-Path $OutputDir (Split-Path -Leaf $source)
    Copy-Item -LiteralPath $source -Destination $target -Force
    $verify = Get-AuthenticodeSignature -LiteralPath $target
    $results += [ordered]@{
        file = $target
        status = [string]$verify.Status
        signer = $verify.SignerCertificate.Subject
        timestamp = [string]$verify.TimeStamperCertificate
        sha256 = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLower()
    }
    if ([string]$verify.Status -ne "Valid") {
        throw "Signature verification failed for $target"
    }
}

$portableDir = Join-Path $root "dist\AnimeAIStudioAssembleCore"
$portableZip = Join-Path $OutputDir "AnimeAIStudioAssembleCore-1.1.0-portable.zip"
Compress-Archive -Path (Join-Path $portableDir "*") `
    -DestinationPath $portableZip -CompressionLevel Optimal -Force
$results += [ordered]@{
    file = $portableZip
    status = "BUILT"
    signer = ""
    timestamp = ""
    sha256 = (Get-FileHash -LiteralPath $portableZip -Algorithm SHA256).Hash.ToLower()
}

$sums = $results | ForEach-Object {
    "SHA256  $($_.sha256)  $(Split-Path -Leaf $_.file)"
}
$sums | Set-Content (Join-Path $OutputDir "PUBLIC_SHA256SUMS.txt") -Encoding ASCII
$report = [ordered]@{
    generated = (Get-Date).ToString("o")
    certificate_subject = $subject
    self_signed_test = ($subject -like '*Development*')
    timestamp_server = $TimestampServer
    files = $results
}
$report | ConvertTo-Json -Depth 5 |
    Set-Content (Join-Path $OutputDir "public_sign_report.json") -Encoding UTF8
Write-Host "PUBLIC SIGN TEST PASSED"
Write-Host "Report: $(Join-Path $OutputDir 'public_sign_report.json')"
