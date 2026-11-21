# Public Release Pipeline

## What is implemented

`packaging/public_sign.ps1` performs the correct public-release order:

```text
1. Sign AnimeAIStudioAssembleCore.exe
2. Build the Inno Setup installer with the signed executable inside
3. Sign the installer
4. Timestamp both signatures with DigiCert
5. Copy the signed artifacts to dist/public
6. Rebuild the portable ZIP from the signed build
7. Write PUBLIC_SHA256SUMS.txt and public_sign_report.json
```

It refuses to run without a PFX unless `-AllowSelfSigned` is explicitly passed
for a private-beta test. It refuses to label the development certificate as
public.

## Usage

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File packaging\public_sign.ps1 `
  -PfxPath C:\secure\codesign.pfx `
  -PfxPassword '<password>'
```

Private-beta test only:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File packaging\public_sign.ps1 -AllowSelfSigned
```

## Tested result

Tested with the development certificate and DigiCert timestamp server.

```text
Executable signature      Valid
Installer signature       Valid
Timestamp                 DigiCert SHA256 RSA4096 Timestamp Responder
Guard without PFX         Refused
```

Public test artifacts:

```text
dist/public/AnimeAIStudioAssembleCore.exe
SHA256 2992e6954d3bfdb49103053f1f368d09d782643cb984c5baaa69138d945dce09

dist/public/AnimeAIStudioAssembleCore-Setup-1.1.0.exe
SHA256 725c490422d13d7031db6887436aa5998734b27dd89cb4c3e035d8bd4ea8de82

dist/public/AnimeAIStudioAssembleCore-1.1.0-portable.zip
SHA256 6cff8c61c5facb2602a57fe98f61fc3606125adfff10742b1f5224af627ea7c7
```

## Why this is not a public release yet

The signer is still:

```text
CN=Anime AI Studio Development, O=Anime AI Studio
```

Windows users will see an unknown-publisher warning because the root is not
publicly trusted.

To make a public release you must provide:

```text
1. A publicly trusted code-signing certificate (PFX + password)
2. Access to timestamping (DigiCert works)
3. A genuinely clean Windows 11 VM for the installer harness
4. Licensed anime/comic media for the corpus test
5. EULA, privacy policy, third-party notices, support contact
```

## Public release command sequence

```powershell
# 1. Run the automated gate
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\release_gate.ps1

# 2. Build and sign with the public certificate
powershell -NoProfile -ExecutionPolicy Bypass `
  -File packaging\public_sign.ps1 `
  -PfxPath C:\secure\codesign.pfx -PfxPassword '<password>'

# 3. Verify signatures and hashes
Get-AuthenticodeSignature dist\public\AnimeAIStudioAssembleCore-Setup-1.1.0.exe
Get-Content dist\public\PUBLIC_SHA256SUMS.txt

# 4. Install and smoke test in a clean Windows 11 VM
powershell -NoProfile -ExecutionPolicy Bypass `
  -File packaging\clean_vm_test.ps1 `
  -Installer dist\public\AnimeAIStudioAssembleCore-Setup-1.1.0.exe `
  -ExpectedHash 725c490422d13d7031db6887436aa5998734b27dd89cb4c3e035d8bd4ea8de82
```

## Quality improvements still needed

From the real acceptance run:

```text
Use raw, uncaptioned source media for the next acceptance test
Content-aware video crop beyond the guarded first frame
Per-frame source-text regions instead of per-caption detection
Music beat-aware ducking windows
Human rating target >= 7.5/10 (current 5.5/10)
```

From the product/release side:

```text
EULA and privacy screens
Update feed and rollback on a public build
Crash telemetry opt-in and support bundle flow
Clean-VM run on real Windows 11
Licensed corpus for screenshots and demo
Hosted CI execution
```

## Current status

```text
Public signing mechanics:     PASS
Timestamping:                 PASS
Inner executable signed:      PASS
Installer signed:             PASS
Clean app-state test:         PASS, no existing install
Clean Windows 11 VM:          PASS, install/launch/upgrade/uninstall
Public trust:                 BLOCKED, no public certificate
Licensed corpus:              BLOCKED, no licensed media
Public release:               NOT READY
```

The pipeline is public-ready. The signature authority is not.
