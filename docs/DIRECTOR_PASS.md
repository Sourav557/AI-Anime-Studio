# Director Pass v1

## What it does

Director Pass is a pipeline stage between voice generation and timeline
assembly.

```text
voice
  -> Director Pass
       1. score every segment as a hook
       2. move the strongest non-intro segment first
       3. enable loudness normalization
  -> canonical timeline
  -> render
```

## Hook scoring

Signals:

```text
coverage hook score
stakes words (secret, betrayal, kill, hidden, traitor, burn, chaos...)
question mark
exclamation mark
short setup length
current opener bonus
intro / subscribe / logo penalty
```

The report is stored in:

```text
project.settings["director_report"]
```

Example from the real acceptance project:

```json
{
  "applied": true,
  "hook_segment_id": 2,
  "hook_score": 3.0,
  "hook_reasons": ["stakes: burn, chaos, hidden, king"],
  "moved": true
}
```

## Audio normalization

When enabled:

```text
loudnorm I=-14 TP=-1.5 LRA=11
measured values from the real mix
linear normalization
```

This is applied to the final canonical audio mix.

Settings:

```text
Settings -> Output -> Normalize narration loudness
New projects default: on
```

## UI

```text
Settings -> Output
  Director pass: move the strongest hook first
  Normalize narration loudness
```

Both default on for new projects.

## Verification

```text
Director hook tests:               PASS
Real project hook moved:           PASS
Real render with loudnorm:         PASS
Duration 39.733s, 1080x1920, AAC
```

## Not yet implemented

```text
Panel-aware framing
Blur / black / gradient background selection
Per-frame caption-region avoidance
Music ducking beyond the existing audio bus mixer
```

Director Pass v1 covers hook and loudness. Framing is the next quality pass.
