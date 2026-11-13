# Anime AI Studio — Distribution Notes

## Build prerequisites

- Windows 10/11 x64
- Python virtual environment at `venv/`
- `pyinstaller` installed in that environment
- Inno Setup 6+ for the installer step
- FFmpeg and ffprobe available on `PATH`, or bundled separately

## Build

### Assemble Core (verified lightweight build)

```powershell
venv\Scripts\python.exe -m PyInstaller --noconfirm --clean packaging\assemble_core.spec
```

Output:

```text
dist\AnimeAIStudioAssembleCore\AnimeAIStudioAssembleCore.exe
```

This build intentionally excludes optional AI/transcription/ML runtimes. It is
the reliable packaging baseline and has been launched and verified.

### Full studio

```powershell
.\packaging\build_windows.ps1
```

Output:

```text
dist\AnimeAIStudio\AnimeAIStudio.exe
```

## Installer

### Verified per-user installer (no admin required)

```powershell
powershell -ExecutionPolicy Bypass -File packaging\install_core.ps1
```

This verifies the release ZIP SHA256, installs under:

```text
%LOCALAPPDATA%\Anime AI Studio\AssembleCore
```

and creates a Start Menu shortcut. Uninstall with:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\uninstall_core.ps1
```

The release folder also contains double-click wrappers:

```text
Install Anime AI Studio Core.cmd
Uninstall Anime AI Studio Core.cmd
```

### Inno Setup (compiled)

`packaging\assemble_core.iss` is compiled with the portable Inno Setup
compiler extracted under `packaging\tools\innosetup\app\ISCC.exe`:

```powershell
& packaging\tools\innosetup\app\ISCC.exe packaging\assemble_core.iss
```

Output:

```text
dist\installer\AnimeAIStudioAssembleCore-Setup-1.1.0.exe
```

The Setup and the installed executable are signed with the local
`Anime AI Studio Development` self-signed certificate. That certificate must
be trusted on the target machine; it is not a public commercial certificate.

The full studio installer script remains `packaging\anime_ai_studio.iss`.

## FFmpeg

Anime AI Studio currently expects `ffmpeg` and `ffprobe` on `PATH`.
For a sellable installer, bundle a known FFmpeg build and ship its license
and source-offer obligations. Do not assume a user-installed FFmpeg.

## Signed release manifest and updates

```powershell
powershell -ExecutionPolicy Bypass -File packaging\create_release_manifest.ps1
powershell -ExecutionPolicy Bypass -File packaging\verify_release_manifest.ps1
powershell -ExecutionPolicy Bypass -File packaging\update_core.ps1
powershell -ExecutionPolicy Bypass -File packaging\rollback_core.ps1
```

See:

[PUBLIC_RELEASE_READINESS.md](../docs/PUBLIC_RELEASE_READINESS.md)

## Release verification

Run:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\verify_release.ps1
```

It checks:

- Setup signature
- Portable ZIP SHA256
- Installed executable and signature
- Bundled FFmpeg/ffprobe
- A real launch smoke test

## Blocking release items

- Code signing certificate
- Final EULA/privacy review
- FFmpeg redistribution license decision
- Full-repository regression tests
- Long-chapter performance/export tests
- Support contact and update channel
