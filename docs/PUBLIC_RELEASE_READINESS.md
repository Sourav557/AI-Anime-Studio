# Public Release Readiness

## Implemented

```text
Release manifest with version, commit, artifact hashes and sizes
RSA-3072 SHA-256 manifest signature
Public verification key
Manifest verifier
Update script with install backup
Rollback script
```

Files:

```text
packaging/create_release_manifest.ps1
packaging/verify_release_manifest.ps1
packaging/update_core.ps1
packaging/rollback_core.ps1
packaging/release_public.xml
```

Generate:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\create_release_manifest.ps1
```

Verify:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\verify_release_manifest.ps1
```

Install an update:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\update_core.ps1
```

Rollback:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\rollback_core.ps1
```

## Verified

```text
PASS  AnimeAIStudioAssembleCore-Setup-1.1.0.exe
PASS  AnimeAIStudioAssembleCore-1.1.0-portable.zip
RELEASE MANIFEST VERIFIED  version 1.1.0
```

## Security limitation

The manifest signature uses a locally generated RSA key. The private key lives
outside version control in `packaging\keys\release_private.xml`.

This is **not** a public CA code-signing certificate and the manifest is not
served from a trusted update service. A production release still requires:

```text
Purchased CA code-signing certificate
HTTPS update endpoint
Key custody and rotation policy
Signed release notes
Rollback testing on a clean VM
```

## Update flow limitation

No network downloader is implemented. `update_core.ps1` updates from a local
Setup.exe whose hash must match the signed manifest. A production updater still
needs download, resume, and rollback hardening.
