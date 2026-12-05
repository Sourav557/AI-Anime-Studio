# Native Engine Plan

## 1. Decision

Build our own editing engine and keep the existing AI pipeline.

```text
Own:      timeline, edit model, undo, audio mixer, playback clock,
          compositor, media cache, render graph, recovery
Use:      FFmpeg libraries for codecs/containers
          operating-system GPU and audio APIs
Do not use in the editing path:
          QSoundEffect
          QAudioSink
          winsound
          QtMultimedia playback
          mpv audio
```

Writing our own H.264/HEVC decoder is not independence; it is wasted effort. Filmora,
CapCut and DaVinci all license or embed codec implementations. Independence means
owning the editing engine, not reimplementing codec standards.

## 2. Current System

```text
UI:             PySide6, one large widget-based editor
Project:        JSON Project/Segment + Timeline model
AI pipeline:    ingest, analysis, script, narration, voice, export
Preview:        Qt image pipeline + FFmpeg + mpv fallback
Audio:          QAudioSink -> QSoundEffect -> winsound fallbacks
Media cache:    Python MediaCache (probe, thumbnail, waveform)
Recovery:       autosave + RecoveryJournal
Tests:          115 isolated test files
Packaging:      PyInstaller one-dir + Inno Setup
```

### Proven strengths

```text
AI recap pipeline
comic/manhwa ingest
narration/voice workflow
project persistence
automated core tests
```

### Structural weaknesses

```text
1. Editor and playback run in the Python UI process.
2. Audio has no single owned mixer or sample clock.
3. Timeline painting and hit-testing scan Python objects.
4. Project load constructs large UI state before first usable frame.
5. Preview depends on FFmpeg subprocesses and a child mpv surface.
6. No deterministic installed-app UI test.
7. No version/build provenance displayed in the app.
8. No engine boundary: UI failures can kill the editor.
```

## 3. Why It Freezes

```text
main thread:
  load project
  build widgets/pages
  populate media models
  probe media
  construct timeline
  extract thumbnails/waveforms
  paint the timeline
```

Any one of these can exceed the Windows message-loop timeout and produce
“Not Responding.”

The deferred Assemble page reduced the work but did not remove the root cause:
the UI thread still owns media and playback work.

## 4. Target Architecture

```text
+------------------------------------------------------+
| PySide6 shell                                        |
|  home, script, voice, export, dialogs                |
+---------------------------▲--------------------------+
                            | pybind11 / IPC
+---------------------------|--------------------------+
| engine_service.exe                                   |
|                                                      |
|  TimelineModel     immutable clips, tracks, patches  |
|  CommandStack      undo/redo, transactions           |
|  MediaCache        SQLite + disk LRU                 |
|  DecodePool        FFmpeg libav, frame pool          |
|  AudioMixer        float32 48 kHz, gain, ducking     |
|  AudioOutput       WASAPI via miniaudio              |
|  Compositor        D3D11/OpenGL, shared textures     |
|  PlaybackClock     one sample clock                  |
|  RenderGraph       preview/export                    |
|  Recovery          write-ahead journal               |
+------------------------------------------------------+
```

### Process boundary

Start with an in-process pybind11 module for speed of development, then move to a
separate `engine_service.exe` for crash isolation. The UI must never decode, mix or
paint video frames directly.

### Threads

```text
UI thread:        input, widget updates only
Decode threads:   packet/frame decode
Audio thread:     real-time mixer/output (no Python, no locks)
Render thread:    GPU composition
Cache thread:     proxies, thumbnails, waveforms
```

### Timeline

```text
immutable clip snapshots
persistent IDs
track targeting
linked A/V
magnetic snapping
range queries by time, not full scans
```

## 5. Dependencies and Independence

| Area | Choice | License | Own or depend |
|---|---|---|---|
| Codecs | FFmpeg libav | LGPL/GPL build-dependent | depend |
| Audio device | miniaudio/WASAPI | public domain | depend minimally |
| GPU | D3D11/OpenGL | OS | depend |
| Bindings | pybind11 | BSD | depend |
| Cache DB | SQLite | public domain | depend |
| Timeline | our C++ | ours | own |
| Mixer | our C++ | ours | own |
| Compositor | our C++ | ours | own |
| Playback clock | our C++ | ours | own |
| Media cache | our C++ | ours | own |

Legal: H.264/HEVC patent licensing must be reviewed before commercial distribution.

## 6. Milestones

### M0 — Reproducible baseline (1 week)

```text
version/build stamp in UI and logs
installed build hash
headless synthetic project generator
one-command installed smoke test
```

Acceptance:

```text
every test records exe path, timestamp, hash
no ambiguous “which build was tested”
```

### M1 — Timeline core (3 weeks)

```text
C++ TimelineModel
CommandStack
JSON compatibility adapter
unit tests
```

Acceptance:

```text
1000 clips load in memory in <100 ms
cut/trim/undo/redo under 16 ms
```

### M2 — Audio engine (3 weeks)

```text
float32 mixer
WASAPI output
sample clock
gain/ducking
WAV/AAC decode through libav
```

Acceptance:

```text
narration audible in installed app
play/pause/seek sync within 20 ms
no QSoundEffect/QAudioSink/winsound
```

### M3 — Preview compositor (4 weeks)

```text
decode pool
GPU compositor
proxy playback
frame pacing
```

Acceptance:

```text
30 fps preview on 1080x1920 timeline
seek-to-first-frame <200 ms
no UI thread frame work
```

### M4 — Media cache service (2 weeks)

```text
persistent probe/thumbnail/waveform cache
proxy manifest
LRU eviction
```

Acceptance:

```text
reopen 824-clip project without regenerating assets
cache survives restart
```

### M5 — UI integration (4 weeks)

```text
virtualized timeline widget
engine bridge
remove old playback paths
deferred panels
```

Acceptance:

```text
open 824-clip project <3 s
no Not Responding
```

### M6 — Hardening and release (4 weeks)

```text
crash recovery test
clean-VM install
installer
signing
benchmarks
```

Acceptance:

```text
1000-clip edit session
3 crash/recovery cycles
install/launch/uninstall on clean VM
```

Total: roughly 17–21 weeks for one focused engineer, less with parallel work.

## 7. Immediate Next Seven Days

```text
Day 1  version/build stamp + installed smoke test
Day 2  engine/ CMake skeleton + pybind11 hello module
Day 3  TimelineModel + tests
Day 4  AudioMixer unit tests
Day 5  WASAPI output prototype
Day 6  play a generated WAV from installed app
Day 7  benchmark and decide process boundary
```

## 8. Definition of Done

```text
Installed app:
  opens 824 clips without freezing
  plays narration audibly
  seeks without losing audio
  previews at 30 fps
  recovers after kill
  reports exact build hash
```

## 9. What We Will Not Do

```text
Keep patching Qt audio fallbacks
Claim audio works without installed playback evidence
Add effects before playback is stable
Rewrite codecs
Depend on mpv for audio
```
