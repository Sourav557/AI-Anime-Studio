# Native Offline Director

The editor now has its own deterministic director. It does not call an LLM and
does not need an API key.

```text
provider id: native
model:       native
scope:       Assemble / Agent only
network:     none
```

## What it does

```text
samples local frame metrics
reads the timeline context
trims a long opening when hook weight is high
shortens the longest shots to hit an explicit "under N seconds" target
adds source-narration captions when captions are requested
adds one restrained opening title when a title is requested
routes unassigned audio clips to the dialogue bus
caps every plan at the 40-step agent limit
refuses wipes, speed ramps and slow-motion requests that would damage sync
```

Every step is an existing typed timeline tool, so the normal verifier, diff
review, undo and learning loop still apply.

## Why it exists

```text
offline fallback with no provider key
reproducible baseline for provider A/B tests
a safe director for sync-sensitive work
a place to apply learned skill weights without a model
```

This is not an LLM and does not understand story or images. It is a
conservative craft engine.

## Test result

```text
10 real prompts
0 errors
4 prompts produced safe changes
6 prompts safely refused or found no valid offline change
```

Report: `acceptance/native_director_report.json`

## Limits

```text
identifies face-forward reaction candidates but not emotion or story meaning
cannot transcribe filler words offline without a Whisper model
cannot choose music beats without an audio/music clip
does not invent B-roll or VFX
refuses creative requests it cannot perform safely
```

## Usage

```text
Settings -> AI provider -> native
Model -> native
Assemble -> AI/Agent
```

For Script Studio, Voice or analysis, choose a real AI provider; the native
director intentionally raises a clear error outside Assemble.
