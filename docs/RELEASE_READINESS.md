# Release Readiness — Trusted Beta

Status date: 2026-11-15

## Current gate evidence

```text
Compile:                 PASS
Workflow tests:          47 passed
Core tests:              9 passed
Real-media soak:         1,400 clips / 60 min / 1080p + 4K, PASS
Long render (10 min):    600 s output in 69.4 s, PASS
Long render (60 min):    3600 s output in 924.5 s, 720p, PASS
Memory growth:           0.6 MB during 60-minute render
Export cycles:           3 × 6 s, PASS
Cancellation:            PASS, no orphaned FFmpeg
Release verification:    7 checks passed
Release gate report:     dist/release/release_gate.json
Soak report:             dist/release/soak_report.json
```

Latest soak measurements:

```text
Timeline roundtrip:      0.139 s for 1,400 clips / 60 min
Disk save/load:          0.204 s
25 HD frame extracts:    2.84 s
3 4K frame extracts:     0.82 s
12 s HD export:          3.24 s
3 s 4K export:           3.65 s
10 min 1080p export:     69.4 s
60 min 720p export:      924.5 s
60 min output duration:  3600.0 s
60 min RSS growth:       0.6 MB
6 s export cycles:       1.60 s each
Cancellation cleanup:    no FFmpeg processes left
```

The 60-minute run used 720p because the test machine had 2.49 GB free; 1080p
60-minute rendering needs more temporary disk headroom. A 10-minute 1080p
render passed at 69.4 s.

Latest portable artifact:

```text
dist/AnimeAIStudioAssembleCore-1.1.0-portable.zip
SHA256 6ee3f8efbfcec09e1ca382d277fd6f0f31e6312369526483a9b9707ff950b34a
```

Latest installed artifact:

```text
dist/installer/AnimeAIStudioAssembleCore-Setup-1.1.0.exe
Signature: self-signed development certificate
```

## What is implemented

```text
Native Assemble editor
Source monitor with insert/overwrite
Timeline with four semantic tracks
Bins, sequences, nested sequences and multicam
Keyframe position curves
LUT and audio bus controls
Caption list and caption compositing
Proxy preview and prefetch playback
Export queue, retries, cancel/resume
Atomic autosave, crash recovery and version snapshots
Preset library, sync folder, conflict handling and audit log
Settings and bin history
Signed installer, portable ZIP and release manifest
Automated release gate
Scale tests: 1,320 clips, 800 nested clips, 1,000 undo/redo operations
```

## What is still missing before a public paid launch

### External blockers

These cannot be completed from this repository alone.

| Blocker | Why it blocks release |
|---|---|
| Public CA code-signing certificate | SmartScreen warnings; users cannot verify publisher |
| Timestamping service | Signature expires if certificate expires |
| Clean Windows VM | Install/update/rollback/uninstall not proven on another machine |
| Hosted CI runner | Gate currently runs locally only |
| Support channel and owner | No accountable customer support path |
| Legal review | EULA, privacy and third-party notices are templates |

### Engineering blockers

| Item | Required work |
|---|---|
| Endurance at scale | Real 1-hour/4K project, not only model roundtrip |
| Decoder quality | Prefetch playback is not a continuous decoder ring |
| Video overlay compositing | Paused compositing covers images/captions, not video overlays |
| Effects depth | No effect graph, transitions palette, color scopes or node color |
| Audio depth | No VST/plug-in hosting or advanced routing |
| Collaboration | No review, shared projects or cloud media |
| Update feed | Update scripts exist; signed network feed does not |
| Localization | English-first; no translated UI |
| Accessibility | No screen-reader/keyboard audit |
| Crash/telemetry privacy | Opt-in telemetry exists; policy and retention need review |

## Release gate

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\release_gate.ps1
```

Options:

```text
-SkipTests    skip compile/tests
-SkipVerify   skip installed-release verification
```

The gate writes:

```text
dist/release/release_gate.json
```

## Minimum trusted-beta exit criteria

```text
[ ] Publicly trusted signed installer
[ ] Clean Windows 11 VM install/launch/update/rollback test
[ ] 60-minute 1080p project, 500+ clips, no crash
[ ] 30-minute 4K project, proxy and direct playback budgets met
[ ] 10 complete export cycles with resume and cancel
[ ] No high-severity open bugs
[ ] Legal review of EULA/privacy/third-party notices
[ ] Support inbox and response target
[ ] Published SHA256 and release notes
```

## Recommended next engineering order

1. Real media soak harness with FFmpeg-generated 1080p/4K media.
2. Clean-VM release checklist automation.
3. Public CA signing and timestamping.
4. Crash-free session telemetry and support bundle review.
5. Effect/transition depth and video-overlay compositing.
6. Collaboration and update feed only after the beta gate passes.
