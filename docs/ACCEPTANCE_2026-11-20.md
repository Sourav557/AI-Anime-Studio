# Real Project Acceptance — 2026-11-20

## Scope

First full real-product run using the canonical timeline.

```text
Source:   qa_webtoon_live_demo.mp4
Duration: 39.5s
Format:   1080x1920 source, vertical
Provider: Gemini (gemini-flash-lite-latest)
Voice:    Edge TTS
Render:   canonical editor timeline, 1080x1920, 30 fps
```

Command:

```powershell
venv\Scripts\python.exe cli.py run-all qa_webtoon_live_demo.mp4 `
  --out acceptance\recap.mp4 `
  --project-out acceptance\project.json `
  --provider gemini --model gemini-flash-lite-latest
```

## Final verified output

```text
acceptance/recap_grouped.mp4
duration  39.733s
video     H.264 1080x1920
audio     AAC 48kHz stereo
size      8.1 MB
scenes    6
captions  17 phrases
```

## Stage results

```text
Ingest             6 scenes detected
Transcribe         6 segments, 94 word timestamps
Script             Gemini narration per segment
Voice              6 narration WAVs generated
Canonical timeline 6 video + 6 audio + 17 caption clips
Render             completed
```

## Bugs found and fixed

### 1. CLI did not expose Gemini / DeepSeek

The CLI only accepted Anthropic, OpenAI, Ollama and Mock.

Fixed:

```text
anthropic, openai, deepseek, gemini, omniroute, ollama, mock
```

### 2. Whisper 1.2.1 incompatible with av 19

faster-whisper passed `metadata_errors` to `av.open`, which av 19 removed.

Fixed with a narrow compatibility shim in `core/transcribe.py`.

Verified against real audio:

```text
"Shocking proof exposes a hidden trader colluding with Pabella..."
```

### 3. Canonical concat failed on SAR mismatch

FFmpeg:

```text
Input link parameters (1080x1920, SAR 4096:4095) do not match
output link (1080x1920, SAR 1:1)
```

Fixed with `setsar=1` after scale/pad in the editor renderer.

### 4. Word-level captions rendered as overlapping one-word clips

Before:

```text
individual words on separate caption clips
multiple captions visible at once
timing rebased twice
```

Fixed in `core/editor/model.py` with `caption_groups()`:

```text
max 7 words
max 42 characters
max 2.8s per phrase
timing relative to the segment, not the whole source
```

Result: 94 words → 17 readable caption phrases.

## Quality review

| Area | Score | Notes |
|---|---:|---|
| Hook | 6/10 | Starts on a panel, no branded intro. |
| Story clarity | 6/10 | Dialogue is readable, but the source already has burned-in text. |
| Pacing | 6/10 | Six even scenes; no strong climax escalation. |
| Caption readability | 5/10 | Single line now, but duplicates the source's baked-in captions. |
| Audio | 6/10 | Narration present; needs level/music comparison. |
| Visual framing | 5/10 | Vertical panel, blurred side fill. |
| **Overall** | **5.5/10** | Functional, not yet premium. |

## Caption policy implemented

The policy is now explicit:

```text
safe_area  captions at the top safe area, away from bottom source text
burn_in    captions at the bottom, previous behavior
off        no narration captions
```

Available in:

```text
Settings -> Output -> Captions
CLI: --captions auto|safe_area|burn_in|off
New projects default to auto
```

Automatic detection uses connected-component text detection on sampled frames.

Real demo result:

```text
boxes      168
confidence 1.0
verdict    source captions detected
resolved   safe_area
```

Verified:

```text
acceptance/recap_safe.mp4  captions at top, source text visible at bottom
acceptance/recap_off.mp4   source text only, no duplicate captions
```

## Director Pass v1

Added after the acceptance run:

```text
hook selection moved the strongest segment first
final audio normalized to -14 LUFS, true peak -1.5 dB
```

Real result:

```text
hook segment 2 moved to position 0
reason: stakes: burn, chaos, hidden, king
render: acceptance/recap_director.mp4
duration 39.733s
loudnorm applied from measured -19.36 LUFS
```

Background fill and panel crop added:

```text
acceptance/recap_blur.mp4
frame_fill=blur
SAR normalized after the blur overlay
39.733s, 1080x1920, H.264 + AAC

acceptance/sample_crop.mp4
panel_crop=on
9.0s, 1080x1920
```

Source-aware captions:

```text
17/17 captions moved to top for the pre-captioned demo
unsafe video crop rejected
```

Per-caption and music ducking verification:

```text
17 captions placed per caption time
acceptance/recap_duck.mp4
music bus sidechain-compressed by dialogue
39.733s, 1080x1920, H.264 + AAC
```

See [DIRECTOR_PASS.md](DIRECTOR_PASS.md).

## Remaining product defect

The source video already contains burned-in captions. The app adds narration
captions from Whisper, so the final frame shows both.

The policy is now implemented. Automatic OCR detection of burned-in source
text is still future work; Safe Area and Off are the current mitigations.

## Verdict

```text
Full real pipeline:        PASS
Canonical render:          PASS
Real output playable:      PASS
Quality sellable:          NO, 5.5/10
```

The machinery works end-to-end. The next fix is caption policy and source-text
awareness, not more pipeline plumbing.
