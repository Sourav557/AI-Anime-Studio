# Visual Direction, Candidate Ranking, Evaluation and Export QC

Build: `AssembleCore152`

## Local visual direction

`core/agent/visual_direction.py` samples up to 12 real clip frames and computes:

```text
brightness, contrast, saturation
face count and face area ratio
edge density
visual interest
reaction candidates ranked by face area + contrast
```

The native director uses low visual interest first when trimming for duration,
preserves face-bearing opening shots unless the user explicitly asks to tighten,
and reports reaction candidates. This is local CV, not semantic story vision.

## Reaction-shot detection

Face detection uses OpenCV YuNet/cascade when available and a conservative
skin-region fallback on stripped builds. It identifies **face-forward reaction
candidates**, not emotional understanding.

## Candidate ranking

`core/agent/ranking.py` scores alternative plans by:

```text
tool errors
duration vs explicit target
dropped face-bearing clips
changes made
```

`RecapAgent(max_candidates=2)` applies and ranks alternatives; Autopilot uses two.
The heuristic ranker is augmented by `core/agent/preference_ranker.py`, an
online linear preference model trained from candidate accept/reject feedback.

## Independent rubric evaluation

`core/agent/evaluation.py` loads labeled cases with required tools, forbidden
tools, duration caps, minimum changes and optional human labels. It does not use
a same-model prose judge.

```text
native director: 5 / 5 expert-rubric cases passed
report: acceptance/native_eval_report.json
cases:  acceptance/agent_eval_cases.json
```

The labels are expert rubric labels, **not human audience labels**.

## Export QC

`core/agent/qc.py` checks:

```text
file exists and size
video/audio streams
duration and expected duration
resolution
sample rate and channels
A/V drift
mean and peak volume
```

Real 60-second export:

```text
ok: true
1080x1920, 25 fps, 60.12 s
AAC 48 kHz stereo, 60.0 s
A/V drift 0.12 s
mean -17.0 dB, peak -2.2 dB
```

CLI:

```powershell
python -m core.agent.qc "E:\Anime AI Studio Data\acceptance_audio_60s.mp4" `
  --duration 60 --width 1080 --height 1920
```

## Series-wide and contributor profile

`core/agent/profile.py` stores stable style, cautions, accepted tools and
contributors in `.anime_ai_studio/series_profile.json` beside the episode.
Project-specific decisions stay project-local; stable series taste is shared.
Contributors are names, not authenticated accounts.

## Honest remaining gaps

```text
no neural fine-tuning
no human audience labels or retention data
face detection is not emotion or story understanding
candidate ranking is heuristic, not learned
native director still refuses creative requests it cannot do safely
QC is now called automatically at render completion and blocks delivery on a
hard failure. It still does not automatically retry or repair the export.
series profiles are shared files, not multi-user accounts
```
