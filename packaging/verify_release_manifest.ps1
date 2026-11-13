param(
    [string]$Manifest = "dist\release\release_manifest.json",
    [string]$Signature = "dist\release\release_manifest.sig",
    [string]$PublicKey = "packaging\release_public.xml",
    [string]$ArtifactDir = "dist"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $Manifest)) { throw "Manifest not found: $Manifest" }
if (-not (Test-Path $Signature)) { throw "Signature not found: $Signature" }
if (-not (Test-Path $PublicKey)) { throw "Public key not found: $PublicKey" }

$rsa = [System.Security.Cryptography.RSA]::Create()
$rsa.FromXmlString((Get-Content $PublicKey -Raw))
$bytes = [System.IO.File]::ReadAllBytes((Resolve-Path $Manifest))
$signatureBytes = [Convert]::FromBase64String(
    (Get-Content $Signature -Raw).Trim())
$valid = $rsa.VerifyData(
    $bytes,
    $signatureBytes,
    [System.Security.Cryptography.HashAlgorithmName]::SHA256,
    [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
$rsa.Dispose()
if (-not $valid) { throw "Manifest signature is invalid" }

$data = Get-Content $Manifest -Raw | ConvertFrom-Json
$failures = 0
foreach ($artifact in $data.artifacts) {
    $relative = if ($artifact.path) { $artifact.path } else { $artifact.name }
    $path = Join-Path $ArtifactDir $relative
    if (-not (Test-Path $path)) {
        Write-Host "MISSING  $($artifact.name)" -ForegroundColor Red
        $failures++
        continue
    }
    $hash = (Get-FileHash $path -Algorithm SHA256).Hash.ToLower()
    $size = (Get-Item $path).Length
    if ($hash -ne $artifact.sha256 -or $size -ne $artifact.size) {
        Write-Host "MISMATCH $($artifact.name)" -ForegroundColor Red
        $failures++
    } else {
        Write-Host "PASS     $($artifact.name)  $hash"
    }
}
if ($failures -gt 0) { throw "$failures artifact check(s) failed" }
Write-Host "RELEASE MANIFEST VERIFIED  version $($data.version)  commit $($data.commit)" -ForegroundColor Green
