param(
    [string]$Version = "1.1.0",
    [string]$Setup = "dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe",
    [string]$Portable = "dist\AnimeAIStudioAssembleCore-1.1.0-portable.zip",
    [string]$OutputDir = "dist\release",
    [string]$PrivateKey = "packaging\keys\release_private.xml",
    [string]$PublicKey = "packaging\release_public.xml"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path $Setup)) { throw "Setup not found: $Setup" }
if (-not (Test-Path $Portable)) { throw "Portable ZIP not found: $Portable" }
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
New-Item -ItemType Directory -Path (Split-Path -Parent $PrivateKey) -Force | Out-Null

$rsa = [System.Security.Cryptography.RSA]::Create(3072)
if (Test-Path $PrivateKey) {
    $rsa.FromXmlString((Get-Content $PrivateKey -Raw))
} else {
    $rsa.ToXmlString($true) | Set-Content $PrivateKey -Encoding UTF8
}
$rsa.ToXmlString($false) | Set-Content $PublicKey -Encoding UTF8

$commit = (git rev-parse --short HEAD).Trim()
$manifest = [ordered]@{
    schema = 1
    product = "Anime AI Studio Assemble Core"
    version = $Version
    commit = $commit
    created_utc = (Get-Date).ToUniversalTime().ToString("o")
    minimum_windows = "10.0.19041"
    artifacts = @(
        [ordered]@{
            name = (Split-Path -Leaf $Setup)
            path = "installer\" + (Split-Path -Leaf $Setup)
            kind = "installer"
            sha256 = (Get-FileHash $Setup -Algorithm SHA256).Hash.ToLower()
            size = (Get-Item $Setup).Length
        },
        [ordered]@{
            name = (Split-Path -Leaf $Portable)
            path = (Split-Path -Leaf $Portable)
            kind = "portable"
            sha256 = (Get-FileHash $Portable -Algorithm SHA256).Hash.ToLower()
            size = (Get-Item $Portable).Length
        }
    )
}
$json = $manifest | ConvertTo-Json -Depth 5
$manifestPath = Join-Path $OutputDir "release_manifest.json"
[System.IO.File]::WriteAllText(
    (Resolve-Path $OutputDir).Path + "\release_manifest.json",
    $json, [System.Text.UTF8Encoding]::new($false))
$bytes = [System.IO.File]::ReadAllBytes($manifestPath)
$signature = $rsa.SignData(
    $bytes,
    [System.Security.Cryptography.HashAlgorithmName]::SHA256,
    [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
[System.IO.File]::WriteAllText(
    (Resolve-Path $OutputDir).Path + "\release_manifest.sig",
    [Convert]::ToBase64String($signature),
    [System.Text.UTF8Encoding]::new($false))
$rsa.Dispose()

Write-Host "Manifest: $manifestPath"
Write-Host "Signature: $OutputDir\release_manifest.sig"
Write-Host "Public key: $PublicKey"
Write-Host "Commit: $commit"
