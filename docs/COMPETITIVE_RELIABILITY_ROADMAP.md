# Competitive and Reliability Roadmap

This document compares Anime AI Studio's Assemble editor with CapCut Desktop,
Wondershare Filmora, DaVinci Resolve, Kdenlive, and Adobe Premiere Pro, then
prioritizes what would make the product more advanced **and** more reliable.

It is a product-engineering assessment, not a claim of feature parity.

## Executive summary

The editor has crossed the "advanced prototype" line:

```text
Custom timeline interactions
Property inspector
Rich media cards
Composite preview
Scopes and color tools
Blend modes and retiming
Ducking and multicam angle switching
Signed core installer
Automated release verification
```

The next gap is not another panel. It is **production trust**: reproducible
builds, a real playback engine, recoverable projects, predictable exports,
public signing, crash diagnostics, and clean-machine QA.

Competitors win today on:

```text
Codec/media breadth
GPU-accelerated playback and export
Background render/cache
Project recovery and autosave maturity
Motion tracking and multicam depth
Color management and LUT workflow
Ecosystem, collaboration and support
```

Anime AI Studio can win on:

```text
Anime/comic recap automation
Panel-aware visual analysis
Narration and TTS timing
One integrated pipeline from source to finished recap
```

The product should not try to out-effect CapCut. It should be the most reliable
end-to-end anime recap workstation.

## Competitor scorecard

Ratings are relative and qualitative (1 weak, 5 strong). They are not benchmark
measurements.

| Area | CapCut | Filmora | Resolve | Kdenlive | Premiere | Anime AI Studio |
|---|---:|---:|---:|---:|---:|---:|
| Consumer UX | 5 | 5 | 2 | 3 | 3 | 4 |
| Timeline depth | 4 | 4 | 5 | 5 | 5 | 4 |
| Playback performance | 4 | 4 | 5 | 3 | 5 | 2 |
| Codec/media breadth | 4 | 4 | 5 | 4 | 5 | 2 |
| Color management | 2 | 3 | 5 | 3 | 5 | 2 |
| Motion tracking | 4 | 4 | 5 | 2 | 5 | 0 |
| Multicam | 2 | 3 | 5 | 4 | 5 | 2 |
| Audio post | 2 | 3 | 5 | 4 | 5 | 2 |
| Autosave/recovery | 4 | 4 | 5 | 4 | 5 | 3 |
| Render/caching | 3 | 3 | 5 | 3 | 5 | 2 |
| Collaboration | 4 | 3 | 4 | 1 | 5 | 0 |
| Plugin ecosystem | 2 | 4 | 5 | 2 | 5 | 1 |
| Installer/signing | 5 | 5 | 5 | 3 | 5 | 2 |
| QA/telemetry maturity | 5 | 4 | 5 | 3 | 5 | 1 |
| Anime recap workflow | 2 | 2 | 1 | 1 | 2 | 4 |

### What the competitors do better

**CapCut** wins on speed-to-result, templates, auto captions, effects, and a
polished consumer workflow. Its weak point for this product is that it is not an
anime-recap pipeline.

**Filmora** wins on guided editing, AI assistance, motion tracking, and a broad
effects library. It is still a general-purpose editor first.

**DaVinci Resolve** wins on color management, GPU performance, render cache,
Fairlight audio, multicam, and professional finishing. Its workflow is too heavy
for the target anime-recap user.

**Kdenlive** proves that open-source editing can support multicam, proxies,
scopes, and project archives. It is a useful engineering reference, not a UX
target.

**Premiere Pro** wins on ecosystem, team workflows, codec support, and industry
integration. It is subscription-priced and not recap-specific.

## Where our product is genuinely ahead

```text
Anime/comic source ingestion
Panel and scene understanding
Narration generation and word budgets
TTS timing and fit-to-clip logic
Integrated vertical short generation
Recap-oriented project model
```

These are the reasons a user would choose it over a generic editor. Protect and
deepen them.

## Current reliability assessment

### Build and distribution

```text
Core PyInstaller build works after custom hooks.
Full studio build stalls in PySide6/QtGui.
Build runs in a Conda-based environment, not a clean production venv.
No CI pipeline was found in the repository.
Installer is signed with a self-signed development certificate.
No public CA trust, updater, rollback, or uninstall telemetry.
```

Risk: a release cannot be reproduced confidently on a clean machine.

### Project safety

```text
Autosave timer writes every 1000 ms.
Timeline autosave is atomic.
Undo limit is 100.
There is no crash marker, versioned backup set, or recovery wizard.
The global exception hook prints and shows a dialog but does not write a
structured crash report.
```

Risk: a process crash can still lose the last edit and provides little
diagnostic evidence.

### Playback and compositing

```text
Preview is driven by FFmpeg frame extraction rather than a continuous
decoder/playback engine.
Composite preview is a pre-rendered low-resolution proxy that can be stale.
Reverse JKL playback exists but does not play audio in reverse.
Frame timing is quantized; it is not a frame-accurate broadcast clock.
```

Risk: timeline scrubbing and long-chapter playback are not yet at the
reliability level of Resolve or Premiere.

### Rendering and export

```text
Export is one monolithic FFmpeg filter graph.
There is no resumable export queue, segment checkpointing, or automatic retry.
No hardware encoder selection (NVENC/QSV/AMF) is exposed.
No render cache for unchanged timeline regions.
```

Risk: a failure late in a long export wastes the whole render.

### Media and color

```text
No GPU color pipeline.
No LUT/ACES/Rec.709 management UI.
Limited codec coverage compared with Resolve/Premiere.
Proxy generation exists but needs a clearer background/status workflow.
Relink by filename exists; original path hints and per-file mapping are still limited.
```

### QA

```text
Focused editor suite: 34 passing tests.
Release verifier: 7 checks passing.
No full-repository CI gate.
No UI automation suite.
No golden-frame render comparison.
No performance budget tests.
No clean Windows VM test.
```

## How to make it more advanced

### P1: Playback engine

Replace per-seek frame extraction with a continuous decode path:

```text
Decoded-frame ring buffer
Background prefetch
Proxy/optimized media by default for 4K
Audio-clock-driven playback
Frame-accurate seek and step
Dropped-frame indicator
```

Acceptance:

```text
1080p proxy timeline: sustained 30 fps playback
4K source with proxy: sustained 24 fps
Seek latency under 120 ms
No UI thread blocking over 16 ms during playback
```

### P2: Resumable render pipeline

```text
Split export into per-segment renders
Persist segment completion manifest
Retry failed segments
Show per-segment progress
Allow pause/resume/background export
Hardware encoder selection
```

Acceptance:

```text
Killing the app mid-export and restarting resumes completed segments.
A failed segment retries without re-rendering the whole timeline.
```

### P3: Color management

```text
Input color space tagging
Rec.709 working space
LUT import and preview
Scopes tied to final output
Export color-space validation
```

### P4: Motion tracking

```text
Point/region tracker
Track forward/backward
Convert track to position keyframes
Manual correction
```

Motion tracking is the largest obvious capability gap versus Resolve/Premiere.

### P5: Multicam depth

Current multicam is per-clip angle switching, not synchronized multicam editing.

```text
Sync by timecode/audio waveform
Multicam viewer
Angle cuts as editable events
```

### P6: Audio post

```text
Music bus
Narration bus
Per-bus ducking controls
Loudness normalization
Waveform zoom
```

## How to make it more reliable

### R1: Reproducible clean build

```text
Non-Conda Python 3.12 venv
Locked requirements
Separate editor and AI-pack specs
Build in CI from a clean checkout
Artifact hashes published
```

Acceptance: two clean machines produce the same installer hash and both launch.

### R2: Crash and recovery system

```text
Rotating autosave versions
Crash marker written at startup, cleared on clean exit
Structured crash report with app version and log tail
"Recover project" dialog
Opt-in diagnostic upload
```

Acceptance: forced kill during editing recovers within 5 seconds without manual
file surgery.

### R3: Release gate

Extend the current verifier:

```text
Signature and checksum
Fresh install
Launch smoke test
Import sample project
Composite preview
Short export with audio
Uninstall and verify cleanup
```

### R4: Test pyramid

```text
Unit tests for model/commands/render filters
Golden-frame tests for color, transform, blend, captions
Timeline interaction tests
Export integration tests with short media
Performance tests with 500- and 2,000-clip timelines
Full-repository suite in CI
```

### R5: Telemetry with consent

```text
Opt-in only
Crash-free session rate
Export success rate
Playback dropped-frame rate
Startup time
No media content or project names
```

### R6: Public signing and updates

```text
Commercial CA code-signing certificate
Signed installer and uninstaller
Signed update manifest
Rollback to previous version
```

## Implemented in this goal

```text
Versioned autosave snapshots
Crash marker and recovery prompt
Parent-app shutdown now clears the crash marker explicitly
Single-instance guard prevents concurrent editor processes
Autosave failures are logged and surfaced
Recovery picker across autosave versions
Structured crash reports
Resumable normalized-clip export cache
Render manifest with per-clip signatures
Encoder selection: libx264, NVENC, QSV, AMF
Playback frame prefetch cache
Proxy-first preview extraction
Dropped-frame readout
Pinned editor/build requirements
Clean Windows build script
GitHub Actions editor CI
Golden-frame render test
Performance budget tests
Cancellable export with cache retained for resume
Pause/resume export at segment boundaries
Sequential multi-resolution batch export
Persistent export queue with resume after restart
Per-job retries and continue-on-failure policy
Explicit editor shutdown clears crash marker
Media relinking by filename across a chosen folder
Template-based motion tracking to overlay position keyframes
```

Still open:

```text
True continuous decoder (prefetch is a stopgap)
Automatic background queue retry across app restarts
Hosted CI execution (workflow added; clean local env verified)
Motion tracking
Synchronized multicam
Color management/LUTs
Audio buses/loudness
Public CA signing and updater
Clean-VM QA
Golden-frame/performance budgets
```

## Metrics to enforce

```text
Crash-free sessions                 > 99.5%
Successful exports                  > 99%
Autosave recovery time              < 5 s
Cold start                          < 8 s
1080p proxy playback                >= 30 fps
4K proxy playback                   >= 24 fps
Timeline UI stall                   < 16 ms
Project save                        atomic, never truncated
Long export resume                  works after forced kill
```

## 90-day plan

### Weeks 1-2

- Clean non-Conda production venv
- CI build and test pipeline
- Full editor suite in CI
- Split AI pack from editor installer

### Weeks 3-4

- Continuous playback engine
- Frame-accurate seek
- Dropped-frame indicator
- Relink missing media

### Weeks 5-6

- Versioned autosave and recovery wizard
- Structured crash reports
- Opt-in telemetry

### Weeks 7-8

- Resumable export queue
- Hardware encoder selection
- Golden-frame render tests

### Weeks 9-10

- Color management and LUT support
- Loudness normalization
- Clean Windows VM QA

### Weeks 11-12

- Public code signing
- Signed updater and rollback
- Release candidate freeze

## What not to do

```text
Do not chase every CapCut effect.
Do not bundle every ML runtime into the editor installer.
Do not claim commercial parity without clean-machine evidence.
Do not add more panels before playback and recovery are trustworthy.
```

## Sources

- CapCut strengths/gaps overview:
  https://www.rfp.wiki/design-multimedia/media-entertainment/video-editing-software/capcut
- Filmora review and feature context:
  https://ranktora.com/filmora-review/
- DaVinci Resolve GPU/proxy workflow:
  https://mundobytes.com/en/DaVinci-Resolve%3A-How-to-maximize-GPU-performance-and-workflow-with-proxies-for-smooth-editing/
- Resolve 21.1 announcement:
  https://www.thebroadcastbridge.com/content/entry/22316/blackmagic-design-announces-davinci-resolve-21.1
- Filmora guide used earlier:
  https://filmora.wondershare.com/guide/filmora-12-user-guide-for-mac.pdf
- Existing product comparison and release reports in this repository.
