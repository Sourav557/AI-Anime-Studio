# Commercial Readiness Audit — 22 November 2026

## Verdict

**Not ready to sell to the public.**

Usable as a private beta or internal automation tool. It is not competitive with
CapCut, Descript, OpusClip or a produced YouTube manhwa recap.

## Evidence collected

### Automated tests

```text
First full run:
166 passed
1 failed: tests/test_editor_stream.py::test_frame_stream_decodes_frames
Suite did not finish green

Standalone rerun:
2 passed

Second full run after a longer stream timeout:
Stopped around 48% with no summary

Third full run with widget cleanup:
Stopped around 61% with no summary

Isolated full suite:
103/103 files passed
Report: dist/release/isolated_test_report.json
```

The monolithic pytest process still hangs because of Qt test-order
contamination. The deterministic release runner is:

```powershell
venv\Scripts\python.exe tools\run_tests_isolated.py
```

It is now the supported full-suite command. The monolithic run remains a known
issue and must not be used as release evidence.

### Release verifier

```text
Setup signature          PASS
Portable checksum        PASS
Installed executable     PASS
Bundled ffmpeg/ffprobe   PASS
Launch smoke test        PASS
7/7 PASS
```

### Clean Windows 11 VM

Rerun on the latest installer:

```text
Install                  PASS
Launch                   PASS
Upgrade                  PASS
Uninstall                PASS
Project preserved        PASS
```

### Current package was stale; now rebuilt

```text
Installer timestamp: 23 Nov 2026 08:20
Installer SHA256:    cb4f2bbd69f56dfb902fdf3311563cfcf9062410f52a592ca6d241c67f5ac09d
Portable SHA256:     c0c8aa1054c3b1fad169ac7e386849dd69bd4882c1e0c8071e6c6648ce1f6120
Release gate:        22/22 PASS (selected workflow/core tests)
```

The latest build is installed and launches. The clean Windows 11 VM was rerun
on this installer:

```text
Install                  PASS
Launch                   PASS
Upgrade                  PASS
Uninstall                PASS
Project preserved        PASS
```

## Competitive comparison

| Capability | Anime AI Studio | CapCut | Descript | OpusClip | InVideo |
|---|---|---|---|---|---|
| Mature timeline | Basic | Strong | Transcript-first | Clip-based | Template |
| AI agent editing | Basic | Limited | Limited | Clipping | Prompt-based |
| Comic panel ingest | Yes | No | No | No | No |
| Character voices | Settings only | No | AI voices | No | AI voices |
| Music/SFX library | None bundled | Large | Limited | B-roll | Large |
| Beat sync / B-roll | No | Yes | No | Yes | Partial |
| Face/active speaker | No | Yes | Yes | Yes | Partial |
| Auto captions | Yes | Yes | Yes | Yes | Yes |
| Cloud collaboration | No | Yes | Yes | Yes | Yes |
| Mobile app | No | Yes | Yes | Web | Web |
| Public CA signature | No | Yes | Yes | Yes | Yes |
| Support/updates | No | Yes | Yes | Yes | Yes |
| Human 8/10 benchmark | Not run | Mature | Mature | Mature | Mature |

Pricing references:

- [CapCut pricing changes](https://www.capcut.com/help/pricing-change)
- [Descript 2026 reality](https://github.com/social-media-skills/skills/blob/f28cef2b7067ec64e79c9d85421c022c06659e03/skills/descript/references/descript-2026-reality.md)
- [OpusClip pricing](https://rightaichoice.com/tools/opusclip)
- [InVideo review](https://theaiagentindex.com/agents/invideo)

## Current output quality

```text
Last full chapter: 100 seconds
32 panels
Ji-u named
7 panels with speech-bubble text
Kokoro narrator
Captions, blur fill, ambient bed
```

Still fails:

```text
Narration remains image summary
No character performances
No licensed music/SFX
No B-roll or reaction shots
No human rating
```

## Sellability blockers

### P0 — cannot ship publicly

```text
No public code-signing certificate
No licensed media corpus
No EULA/privacy legal review
No support channel
No human quality benchmark
Narration not competitive
Monolithic pytest hang (isolated runner passes)
```

## Latest real agent output

```text
Prompt: restructure hook, tighten, J/L cuts, lower-third title,
        grade picture, set export
Model: DeepSeek
Changes: 35
Warnings: 6 (caption collisions)
Duration: 98.8s
Output: acceptance/agent_edit.mp4
Internal score: 7.2/10
```

Problems visible in the render:

```text
Source text “CHATTER” appears as a caption
Picture is washed out / too dark from the grade
No B-roll or music because no licensed assets exist
Caption collisions were detected but not repaired
```

## Agent capability check

The real DeepSeek agent produced 39 timeline changes and 2 safety warnings on
the webtoon project.

Implemented tools:

```text
trim_clip, split_clip, move_clip, delete_clip, set_speed, set_volume,
set_transition, add_caption, add_title, apply_effect, set_bus,
set_jl_cut, insert_broll, reframe_subject, beat_sync, trim_silence,
select_music, set_color_grade, set_keyframes, multicam_cut
```

Implemented agent loop:

```text
planner -> typed patch -> verifier -> critic -> repair -> apply/undo
```

Added media analysis:

```text
OpenCV YuNet face detection model
Skin-tone fallback when the model is unavailable
Energy/autocorrelation BPM detection
Waveform silence detection and muting
Whisper word-level filler detection and muting
Mood-keyword music selection and SFX folder selection
Agent export-decision markers applied to project settings
```

Still not studio-grade:

```text
Active speaker is largest face, not lip-sync
BPM is onset/autocorrelation, not a trained downbeat model
Music mood is filename/audio-feature matching, not CLAP embeddings
Fillers are muted, not cut out
Export decision does not start the renderer automatically
```

### P1 — needed to compete

```text
Real B-roll and reaction shots
Beat-synced music
Face/subject tracking
Expressive multi-character voices
Cloud render and collaboration
Update feed and rollback
Crash telemetry consent
```

## Honest market position

```text
As a $20–30/month AI editor:       no
As a $10–20 one-time utility:      maybe, clearly labelled beta
As a professional studio tool:     no
As a YouTube manhwa recap product: no
```

## What must happen before a public sale

```text
1. Make full test suite green and deterministic
2. Rebuild installer from latest code
3. Run clean-VM harness on the new installer
4. Public code-signing certificate
5. EULA, privacy and third-party notices reviewed
6. Three-reviewer blind benchmark >= 8/10
7. Licensed corpus and music/SFX
8. Support inbox and refund policy
9. Public release notes and known-issues page
```

## Recommendation

Do not sell it as a professional editor.

If you need revenue now, the only defensible offer is:

```text
“Private beta: automatic first cut for webtoon recaps.
No licensed media included. Not a replacement for a human editor.”
```

That is honest. The current product is not yet the professional tool the
marketing would need.
