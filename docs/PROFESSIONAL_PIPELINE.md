# Professional Auto Edit Pipeline

Build: `AssembleCore169`

## What is implemented

```text
AutoEditWorker QThread + progress dialog
native AI story pass
preflight: relink/drop missing media, repair captions
story graph: hook / conflict / payoff
word-level transcript cut planner
audio continuity repair
technical acceptance gate
local B-roll / music / SFX asset library
text-aware B-roll matching
Ken Burns pan/zoom/rotation
face-tracked still reframe
colour grade
QC gate
guarded L4 delivery decision
candidate edit ranking
```

## Measured acceptance

Real `full_chapter_clean` Auto Edit:

```text
clips: 105
duration: 122.45s
captions: 31
caption overlaps: 0
dialogue clips: 32
dialogue gaps: 0
video gaps: 0
B-roll: 6
music beds: 1
SFX: 3
motion clips: 32
graded clips: 32
quality: 8.0/10 structural
technical acceptance: pass
L4 delivery: disabled
```

45-second render QC: pass.

Evidence: `acceptance/professional_report.json`

## New modules

```text
core/agent/professional.py      technical acceptance + delivery gate
core/agent/transcript_edit.py   word-level cuts, fillers, pauses, repeats
core/audio/finish.py            continuity, mastering chain, room tone
core/agent/active_speaker.py    face track + smooth reframe keyframes
core/agent/candidates.py        multiple editorial directions + ranking
core/agent/asset_library.py     B-roll/music/SFX packs + text matching
core/agent/ranking.py           candidate scores and no-change penalty
```

## Tests

```text
professional modules: 8 passed
Auto Edit: 5 passed
agent regression: 121 passed
```

## What is still not real

```text
semantic VLM: no local/remote vision-language model is installed
word timestamps: generated only when a Whisper model is available
speaker diarization: not installed; active reframe is face-box based
human ratings: no labelled editor/audience dataset
retention: no audience data
L4: gate works but delivery is disabled
candidate ranking: module exists; Auto Edit still commits one plan
```

## Honest conclusion

This is a strong technical first-pass pipeline with real assets and hard
acceptance checks. It is not yet a proven professional editor because taste,
semantic story understanding and human evaluation are not measured.
