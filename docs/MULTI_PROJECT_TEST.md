# Multi-Project Edit Test

Date: 2026-12-08
Build: `AssembleCore158`
Agent: native offline director
Provider comparison: DeepSeek `deepseek-chat`

## Test setup

```text
3 projects
  original_comic.json
  full_chapter_clean.json
  pilot_3min.json

baseline and edited cuts rendered at 540x960, 25 fps, first 45 seconds
every export inspected by core.agent.qc
every output sampled at start/middle/end for brightness, contrast and faces
DeepSeek fresh-vs-learned comparison on the same projects
```

## Actual results

| Project | Edit made | Duration | QC |
|---|---|---|---:|
| original_comic | one opening title | 32.16 -> 32.16 | pass |
| full_chapter_clean | trimmed opening shot; added source caption | 45.00 -> 43.92 | pass |
| pilot_3min | silence-trimmed three narration clips | 44.92 -> 44.92 | pass |

```text
original:       1 change, 0 errors
full_chapter:   2 changes, 0 errors
pilot:          3 changes, 0 errors
```

## Bugs found and fixed during this test

```text
1. non-RIFF .wav file crashed silence analysis
   fixed: controlled tool error with actionable message.

2. dead-air analysis read a path that was not in the agent context
   fixed: source_path is included in planner context.

3. "under 60 seconds" on a 191s timeline applied 40 partial trims
   and destroyed the first 45 seconds without reaching the target
   fixed: native director refuses an unreachable target instead of
   shipping a misleading partial cut.

4. source audio was 2.6s shorter than video on original_comic
   fixed: export pads short audio with silence; QC now shows exact match.
```

Before and after fix on the pilot:

```text
before: 44.92s -> 28.92s, destructive partial target
after:  44.92s -> 44.92s, dead-air trims only, QC pass
```

## What the agent actually improved

```text
full_chapter:
  shorter opening
  source narration caption added
  QC remains clean
  face count preserved at sampled frames

pilot:
  three dead-air audio trims
  no picture duration change
  no QC drift

original:
  title added
  no picture change
```

## What it learned

DeepSeek fresh vs learned, same prompt:

| Project | Fresh changes | Learned changes | Fresh issues | Learned issues |
|---|---:|---:|---:|---:|
| original_comic | 17 | 17 | 0 | 0 |
| full_chapter | 11 | 9 | 0 | 0 |
| pilot | 32 | 31 | 0 | 0 |

The learned arm was slightly more conservative in two projects and identical in
one, but **not demonstrably better**. Fewer changes can mean cleaner editing or
under-editing.

```text
A learned project rejected wipes twice and accepted trims twice.
It produced fewer edits.
No human quality score proves the reduction is an improvement.
```

## What needs improvement

```text
1. No semantic story vision. Faces and contrast are not story understanding.
2. No human ratings or audience retention data.
3. Learned-arm quality is not statistically proven.
4. Native director is conservative: title, trim, captions, silence only.
5. Candidate ranker is trained only after candidate accept/reject decisions.
6. QC blocks delivery but does not repair or retry automatically.
7. No multi-user accounts; profiles are shared files.
8. No neural fine-tuning.
9. The full-chapter edit is only a 1.08s opening trim + one caption;
   it is not a professional story pass.
10. Pilot did not shorten picture; it only trimmed silence in audio.
```

## Verdict

```text
editing pipeline      works on three real projects
exports              all pass QC after the audio-pad fix
native director       safe, deterministic, conservative
learning             measurable behavior change, not proven quality gain
full autonomy         not achieved
```

Evidence:

```text
acceptance/multi_project_report.json
acceptance/multi_project.log
acceptance/native_director_report.json
```


## Target-duration proof

The native director now deletes low-story beats with ripple and linked audio.

```text
pilot_3min
  source: 191.26s
  edit:   35 beat deletions
  result: 59.04s
  export: 59.08s
  QC:     pass
  frames: faces present at 2s, 30s and 55s
```

This is destructive by design for an explicit duration target. The hook and
payoff are protected; low-importance beats are removed until the target fits.
