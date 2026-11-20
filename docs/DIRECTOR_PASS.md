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

## Background framing

Implemented in the canonical renderer:

```text
blur   scale the source to fill the frame, crop, gaussian blur, overlay content
black  pad the content with black bars
```

Available in:

```text
Settings -> Output -> Frame fill
New projects default to blur
CLI --frame-fill blur|black
```

Verified on the real project:

```text
acceptance/recap_blur.mp4
39.733s, 1080x1920, H.264 + AAC
```

## Content-aware panel crop

For image/comic clips, the editor detects the visible content box:

```text
sample border colour
difference mask
morphological close
largest contour bounding box
normalized crop box
```

The crop box is stored with the clip and applied before scaling:

```text
crop_box: [x, y, w, h] relative to the source
```

Available in:

```text
Settings -> Output -> Auto-crop comic panels to content
New projects default to on
CLI run-all enables it by default
CLI render --panel-crop rebuilds the crop
```

Verified:

```text
acceptance/sample_crop.mp4
9.0s, 1080x1920
```

## Source-aware caption placement

When enabled, the editor samples the source frame for each caption and chooses
the opposite side from detected source text.

```text
source text at bottom -> narration captions at top
source text at top    -> narration captions at bottom
ambiguous             -> top safe area
```

Available in:

```text
Settings -> Output -> Keep captions away from source text
CLI run-all enables it
```

## Video first-frame crop

Video clips are analysed at their in-point. A crop is applied only when the
detected content covers a substantial area:

```text
area >= 35% of frame
width >= 40%
height >= 30%
```

Otherwise the video is left uncropped. This avoids turning a title strip or logo
into the whole picture.

## Music ducking

When audio clips use the `music` and `dialogue` buses:

```text
dialogue mix + effects
music mix
music sidechain-compressed by dialogue
final dialogue + ducked music mix
loudness normalization
```

Settings:

```text
Settings -> Output -> Auto-duck music under narration
New projects default: on
CLI run-all enables it
```

Real verification with a generated music track:

```text
acceptance/recap_duck.mp4
39.733s, 1080x1920, H.264 + AAC
sidechaincompress present in the final graph
```

## Not yet implemented

```text
Gradient fill
Music beat detection for automatic ducking windows
```

Director Pass v1 now covers hook, loudness, background fill, image panel crop,
guarded video crop, per-caption source avoidance and sidechain music ducking.
