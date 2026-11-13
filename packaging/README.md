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

1. Build the PyInstaller folder first.
2. Open `packaging\anime_ai_studio.iss` in Inno Setup.
3. Replace the publisher name and AppId with your own values.
4. Review `docs\EULA_TEMPLATE.txt` with a lawyer.
5. Compile.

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
