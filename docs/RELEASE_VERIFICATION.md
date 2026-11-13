# Release Verification Report

## Core editor release

```text
Setup:      dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe
Portable:   dist\AnimeAIStudioAssembleCore-1.1.0-portable.zip
Installed:  %LOCALAPPDATA%\Programs\Anime AI Studio\AssembleCore
```

## Result

```text
PASS  Setup signature          Valid
PASS  Portable checksum        8d2a78e0ebfaf7c2d5a0fc482150a9e481784795ab0ccfa2fb9faa56551f4c74
PASS  Installed executable     present
PASS  Installed signature      Valid
PASS  Bundled ffmpeg           present
PASS  Bundled ffprobe          present
PASS  Launch smoke test        PID 28632
RELEASE VERIFICATION PASSED (7 checks)
```

Reproduce with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\verify_release.ps1
```

## Not covered

- Public CA trust
- A separate clean Windows VM
- Full AI/transcription/TTS studio package
- Exhaustive project/export regression on a fresh user profile
