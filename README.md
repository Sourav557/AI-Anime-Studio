# Anime AI Studio — Assemble

A Windows-first desktop editor for narrated anime and comic recaps, built with
Python 3.12 and PySide6.

## What it does

```text
Assemble narrated recaps on a four-track semantic timeline
Import and trim source clips, images and audio
Add overlays, captions, keyframes and LUT grades
Organize media in bins and split work into sequences
Nest sequences and switch them on the timeline
Sync multicam angles
Preview with proxies, prefetch and JKL playback
Export through a retrying, resumable batch queue
Recover work after a crash with autosave and version snapshots
Share export presets through a sync folder with conflict handling
```

## Quick start

```powershell
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python main.py
```

## Download the installed app (Windows)

The ready-to-run installed build is published on the
[Releases page](https://github.com/Sourav557/AI-Anime-Studio/releases/latest).

1. Download `AnimeAIStudioFull-1.1.0-windows-x64.zip`.
2. Extract it to a folder such as `C:\Anime AI Studio`.
3. Run `Launch Anime AI Studio.cmd`.

The app stores its data under `%LOCALAPPDATA%\AnimeAIStudioData` by default; set
`ANIME_DATA_DIR` to use another folder. API keys are not included — provide them
through environment variables or the app settings.

Release build:

```powershell
venv\Scripts\python -m PyInstaller --noconfirm packaging\assemble_core.spec
```

## Tests and release gate

```powershell
venv\Scripts\python -m pytest -q --no-header -p no:cacheprovider tests
venv\Scripts\python tools\soak_harness.py --full --long --long-minutes 60 --cycles 3
venv\Scripts\python tools\soak_harness.py --full --corpus samples\test.mp4 --corpus-minutes 60 --cycles 1
venv\Scripts\python tools\soak_harness.py --full --project-4k-minutes 30 --cycles 1
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\release_gate.ps1 -LongSoak -SoakMinutes 60 -Corpus samples\test.mp4 -CorpusMinutes 60 -Project4K 30
```

Overlay-heavy timelines are composited in 5-minute branches using four workers,
then concatenated. The 60-minute corpus renders in about 15.6 minutes.

The gate writes `dist/release/release_gate.json` and runs a real-media soak that
generates 1080p/4K footage, builds a 60-minute timeline, renders a full 1080p
export, samples Python and FFmpeg child-process RSS, repeats export cycles and
verifies cancellation with no orphaned FFmpeg processes.

## Release status

```text
Current artifact:   Assemble Core 1.1.0
Installer:          self-signed, not publicly trusted
Platform:           Windows
Gate:               compile, 47 workflow tests, 9 core tests, real-media soak, 7 release checks
```

Read [RELEASE_READINESS.md](docs/RELEASE_READINESS.md) before distributing or
selling this build. It lists the remaining trusted-beta exit criteria.

## Documentation

```text
docs/RELEASE_READINESS.md       release blockers and exit criteria
docs/PRODUCTION_TRUST_REPORT.md recovery, export, playback and diagnostics
docs/UI_WORKFLOW_AUDIT.md       editor workflow capabilities and gaps
docs/PRODUCT_GAP_AUDIT_2026.md  competitive UI and product gap audit
docs/COMPARISON_2026_FINAL.md   final competitor comparison
docs/UI_COMMERCIAL_AUDIT.md     commercial UI audit and redesign direction
docs/UNIFIED_STUDIO.md          canonical timeline and unified render path
docs/ACCEPTANCE_2026-11-20.md   first real end-to-end acceptance run
docs/DIRECTOR_PASS.md           hook selection and loudness normalization
docs/PUBLIC_RELEASE.md          public signing pipeline and blockers
docs/RECAP_COPILOT.md           editing agent, tools and provider keys
docs/PUBLIC_RELEASE_READINESS.md manifest, update and signing status
docs/PRIVACY.md                 local data, providers and telemetry
docs/EULA.md                    license template requiring counsel review
docs/LICENSES.md                dependency license inventory
docs/PERFORMANCE_BUDGETS.md     playback and render budgets
```

## Honest limitations

This is not a Resolve or Premiere replacement.

```text
No public CA signature
No clean-VM QA yet
No macOS/Linux build
No collaboration or cloud review
No effect graph, node color or plug-in hosting
Prefetch playback, not a continuous decoder ring
Optional AI/transcription/TTS components are not in the Assemble Core build
```

## License

The application is proprietary. Third-party components retain their own licenses;
see [docs/LICENSES.md](docs/LICENSES.md). PySide6 is LGPL v3. The bundled FFmpeg
build's configuration must be reviewed before commercial distribution.
