param(
    [string]$Installer = "",
    [string]$ExpectedHash = "",
    [switch]$AllowExisting,
    [switch]$LeaveInstalled,
    [string]$Report = "dist\release\clean_vm_report.json"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Installer) {
    $Installer = Join-Path $root "dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe"
}
$Installer = [IO.Path]::GetFullPath($Installer)
$installDir = Join-Path $env:LOCALAPPDATA "Programs\Anime AI Studio\AssembleCore"
$exe = Join-Path $installDir "AnimeAIStudioAssembleCore.exe"
$uninstaller = Join-Path $installDir "unins000.exe"
$sentinelDir = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "AnimeAIStudioCleanVM"
$sentinel = Join-Path $sentinelDir "preserve_project.json"
$steps = @()
$failed = $false

function Add-Step {
    param([string]$Name, [string]$Status, [string]$Detail = "")
    $script:steps += [ordered]@{
        name = $Name
        status = $Status
        detail = $Detail
    }
    if ($Status -eq "FAIL") { $script:failed = $true }
    $color = if ($Status -eq "PASS") { "Green" } else { "Red" }
    Write-Host "$Status $Name $Detail" -ForegroundColor $color
}

function Invoke-Process {
    param([string]$File, [string[]]$Arguments)
    $quotedArgs = $Arguments | ForEach-Object {
        if ($_ -match '\s') { '"' + $_ + '"' } else { $_ }
    }
    $command = '"' + $File + '" ' + ($quotedArgs -join ' ')
    & cmd.exe /c $command
    return $LASTEXITCODE
}

try {
    if (-not (Test-Path -LiteralPath $Installer)) {
        throw "Installer not found: $Installer"
    }
    Add-Step "Installer exists" "PASS" $Installer

    $signature = (Get-AuthenticodeSignature -LiteralPath $Installer).Status
    if ($signature -ne "Valid") {
        throw "Installer signature is $signature"
    }
    Add-Step "Installer signature" "PASS" "Valid"

    if ($ExpectedHash) {
        $actual = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLower()
        if ($actual -ne $ExpectedHash.ToLower()) {
            throw "Installer SHA256 mismatch"
        }
        Add-Step "Installer hash" "PASS" $actual
    }

    $existing = Test-Path -LiteralPath $exe
    if ($existing -and -not $AllowExisting) {
        throw "Existing installation detected; run in a clean VM or pass -AllowExisting"
    }
    Add-Step "Clean preflight" "PASS" $(if ($existing) { "existing install allowed" } else { "no existing install" })

    New-Item -ItemType Directory -Force -Path $sentinelDir | Out-Null
    '{"preserve":true,"created":"' + (Get-Date).ToString("o") + '"}' |
        Set-Content -LiteralPath $sentinel -Encoding UTF8
    Add-Step "Project sentinel created" "PASS" $sentinel

    Get-Process -Name "AnimeAIStudioAssembleCore" -ErrorAction SilentlyContinue |
        Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1

    New-Item -ItemType Directory -Force -Path "C:\Temp" | Out-Null
    $staged = "C:\Temp\anime_clean_vm_setup.exe"
    Copy-Item -LiteralPath $Installer -Destination $staged -Force
    $log = "C:\Temp\anime_clean_vm_install.log"
    $code = Invoke-Process $staged @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
        "/NOICONS", "/NORUN", "/LOG=$log")
    if ($code -ne 0) { throw "Installer exited $code" }
    Add-Step "Install" "PASS" "exit 0"

    if (-not (Test-Path -LiteralPath $exe)) {
        throw "Installed executable missing"
    }
    Add-Step "Installed executable" "PASS" $exe

    $app = Start-Process -FilePath $exe -PassThru
    Start-Sleep -Seconds 6
    $running = Get-Process -Id $app.Id -ErrorAction SilentlyContinue
    if (-not $running -or -not $running.Responding) {
        throw "Application did not launch responsively"
    }
    Add-Step "Launch" "PASS" "PID $($app.Id)"
    Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue

    Get-Process -Name "AnimeAIStudioAssembleCore" -ErrorAction SilentlyContinue |
        Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
    $code = Invoke-Process $staged @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
        "/NOICONS", "/NORUN", "/LOG=$log")
    if ($code -ne 0) { throw "Upgrade install exited $code" }
    Add-Step "Upgrade install" "PASS" "exit 0"

    $startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Anime AI Studio\Anime AI Studio Assemble Core.lnk"
    $desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "Anime AI Studio Assemble Core.lnk"
    if (-not (Test-Path -LiteralPath $startMenu) -and
        -not (Test-Path -LiteralPath $desktop)) {
        throw "No Start Menu or desktop shortcut found"
    }
    Add-Step "Shortcuts" "PASS" "present"

    if ($LeaveInstalled) {
        Add-Step "Uninstall" "SKIP" "-LeaveInstalled"
    } else {
        if (-not (Test-Path -LiteralPath $uninstaller)) {
            throw "Uninstaller missing"
        }
        $code = Invoke-Process $uninstaller @(
            "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
        if ($code -ne 0) { throw "Uninstaller exited $code" }
        Start-Sleep -Seconds 2
        if (Test-Path -LiteralPath $exe) {
            throw "Executable still present after uninstall"
        }
        if (-not (Test-Path -LiteralPath $sentinel)) {
            throw "User project sentinel was removed"
        }
        Add-Step "Uninstall" "PASS" "app removed, user project preserved"
    }
} catch {
    Add-Step "Clean VM test" "FAIL" "$_"
} finally {
    $reportPath = Join-Path $root $Report
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $reportPath) | Out-Null
    [ordered]@{
        generated = (Get-Date).ToString("o")
        os = (Get-CimInstance Win32_OperatingSystem).Caption
        user = $env:USERNAME
        installer = $Installer
        status = if ($failed) { "FAIL" } else { "PASS" }
        steps = $steps
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $reportPath -Encoding UTF8
    Write-Host "Report: $reportPath"
    if ($failed) { exit 1 }
}
