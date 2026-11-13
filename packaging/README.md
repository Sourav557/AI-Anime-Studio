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

### Inno Setup (not yet compiled)

1. Build the PyInstaller folder first.
2. Install Inno Setup 6+ (requires administrator rights).
3. Open `packaging\anime_ai_studio.iss` in Inno Setup.
4. Replace the publisher name and AppId with your own values.
5. Review `docs\EULA_TEMPLATE.txt` with a lawyer.
6. Compile.

Output:

```text
dist\installer\AnimeAIStudio-Setup-1.1.0.exe
```

## FFmpeg

Anime AI Studio currently expects `ffmpeg` and `ffprobe` on `PATH`.
For a sellable installer, bundle a known FFmpeg build and ship its license
and source-offer obligations. Do not assume a user-installed FFmpeg.

## Blocking release items

- Code signing certificate
- Final EULA/privacy review
- FFmpeg redistribution license decision
- Full-repository regression tests
- Long-chapter performance/export tests
- Support contact and update channel
