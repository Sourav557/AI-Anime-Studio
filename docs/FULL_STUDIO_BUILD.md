# Full Studio Build Status

The full-studio PyInstaller spec exists at `packaging/anime_ai_studio_full.spec`.

## Attempted build

```powershell
venv\Scripts\python.exe -m PyInstaller --noconfirm --clean packaging\anime_ai_studio_full.spec
```

The build reaches the PySide6/Qt hooks and then stalls in the `hook-PySide6.QtGui`
stage for more than 20 minutes. The earlier all-dependencies build stalled in the
optional ML hooks instead.

## Current release target

The reliable distribution remains:

```text
dist\AnimeAIStudioAssembleCore
```

The signed core Setup.exe is built from that target.

## Required next work

1. Build inside a clean, non-Conda Python 3.12 environment.
2. Pin production-only AI dependencies.
3. Build the AI/transcription pack separately from the editor.
4. Add a startup compatibility check and user-facing missing-dependency message.
5. Run the full studio on a separate clean Windows VM.

Do not claim the full studio build is complete until these are done.
