# Auto Edit Test Report

Date: 2026-12-08
Build: `AssembleCore168`
Feature: Assemble -> Auto Edit

## What Auto Edit does

```text
closes gaps
shapes pacing
attaches narration with J-cuts
adds auto captions
adds restrained panel motion
adds a cold open
adds a hook title
adds transitions
adds music bed / SFX when configured
```

## Test results

| Project | Before | After | Captions | Second pass | QC |
|---|---|---|---:|---|---|
| original_comic | 32.18s / 12 clips | 29.25s / 27 clips | 14 | identical | pass |
| full_chapter | 123.55s / 64 clips | 124.00s / 126 clips | 61 | identical | pass |
| pilot | 191.26s / 100 clips | 191.38s / 201 clips | 100 | identical | pass |

```text
Auto Edit is now idempotent.
Caption overlaps after auto-edit: 0 on pilot.
Every first 45s export passed QC.
```

UI test:

```text
full_chapter in Assemble
before: 64 clips, 123.55s
after:  126 clips, 124.00s
status: Auto Edit 10.0/10
```

Screenshots:

- [auto_edit_before_ui.png](docs/screenshots/ui_audit/auto_edit_before_ui.png)
- [auto_edit_after_ui.png](docs/screenshots/ui_audit/auto_edit_after_ui.png)

## Bugs found and fixed

```text
1. Second Auto Edit added another cold open and changed duration.
   fixed: cold open is generated once and excluded from re-shaping.

2. Cold open was being re-shaped and re-paired with narration.
   fixed: generated cold open excluded from pacing/narration passes.

3. Auto Edit could leave caption collisions.
   fixed: normalize_timeline runs before returning.

4. Test expected transitions on the wrong clip after cold-open exclusion.
   fixed: cut style includes the cold open; pacing/narration do not.
```

## What improved

```text
idempotent repeat run
zero caption overlap in tested projects
QC-clean render
consistent J-cut narration
caption coverage for every narration segment
panel motion on stills
```

## What is still weak

```text
1. quality_score returns 10.0 for every tested project.
   It measures gaps, voice count, captions and transitions, not editorial quality.

2. Cold open duplicates a source shot from the first three clips.
   It can read as repetition rather than a true teaser.

3. Caption chunks break at six words, not sentence or breath boundaries.
   Example: "Nobody notices the green-scarfed ad" / "the busy courtyard."

4. Auto Edit is index-based, not story-graph-based.
   It does not know hook, conflict or payoff.

5. No semantic frame understanding; panel motion is generic.
6. No audience/human rating to prove the result is better.
7. Auto Edit cannot repair missing media; it needs preflight.
8. No candidate comparison: one deterministic pass, not alternatives.
```

## Verdict

```text
Auto Edit pipeline      stable and idempotent
Exports                 QC pass
Caption collisions      repaired
Visual repetition       cold open still duplicates a shot
Quality score           inflated / not trustworthy
Editorial quality       first-pass assembly, not a director
```

Evidence:

- `acceptance/auto_edit_report.json`
- `acceptance/auto_edit.log`
- `docs/screenshots/ui_audit/auto_edit_before_ui.png`
- `docs/screenshots/ui_audit/auto_edit_after_ui.png`


## Update: Auto Edit now calls the AI agent

The Auto Edit button was connected to the native AI director.

```text
Auto Edit button
  -> AutoEditWorker QThread
  -> RecapAgent + NativeEditorProvider
  -> preflight + story/visual plan
  -> polish_timeline
  -> undoable apply

overflow menu
  -> Classic Auto Edit (deterministic)
```

Manual v163 result:

```text
before: 64 clips / 123.55s
after:  128 clips / 122.45s
quality: 8.4/10
title preserved: full_chapter_demo
captions: sentence-aware, no overlaps
UI: remained responsive during the worker
```

Screenshot: `docs/screenshots/ui_audit/manual_ai_auto_v163.png`

Fixed flaws:

```text
quality score no longer always 10.0
captions use sentence/42-character wrapping
title window is reserved before captions
Auto Edit no longer blocks the UI thread
footer refreshes to the real clip count
second AI Auto Edit does not duplicate the cold open
```

Remaining:

```text
the agent itself makes a small story pass; polish supplies most captions
quality 8.4 is structural, not an audience rating
no semantic vision or human labels
Classic Auto Edit remains available and still duplicates a cold-open shot
```


## v164 manual AI Auto Edit

```text
before: 64 clips / 123.55s
after:  93 clips / 122.45s
quality: 8.0/10 structural
title: full_chapter_demo preserved
captions: 29, agent-owned
cold open: none (AI path)
UI: responsive, progress dialog shown during worker
```

The agent now adds captions itself; deterministic polish skips caption generation
when captions already exist.

Screenshot: `docs/screenshots/ui_audit/manual_ai_auto_v164.png`

Remaining:

```text
first caption starts a few seconds after the title
caption timing across very short shots is still imperfect
quality is structural, not human/audience
no semantic vision
Classic Auto Edit still exists for comparison
```


## v166 fixes

```text
first caption starts 0.07s after the title in timeline data
caption gaps up to 1.5s are closed
agent owns captions; polish no longer adds a second caption set
Classic Auto Edit no longer inserts a cold open
Auto Edit runs in a QThread with a progress dialog
score is explicitly labelled structural
```

Manual v166 result:

```text
64 clips -> 93 clips
123.55s -> 122.45s
quality 8.0/10 structural
title preserved
29 agent captions
no cold open in AI path
```

Screenshot: `docs/screenshots/ui_audit/manual_ai_auto_v166.png`


## v168 professional finishing layer

Local asset packs:

```text
assets/broll   12 cinematic clips incl. vertical variants
assets/music   3 music beds
assets/sfx     impacts, whooshes, cinematic hits
```

Auto Edit finishing now adds:

```text
B-roll overlays at wider cuts
one ducked music bed
restrained SFX hits
Ken Burns pan/zoom/rotation on panels
gentle colour grade
face-aware still reframe
```

Measured result on full_chapter:

```text
clips: 103
B-roll: 6
music: 1
SFX: 3
dialogue narration gaps: 0
quality: 8.0/10 structural
45s render QC: pass
```

Screenshot: `docs/screenshots/ui_audit/manual_pro_auto_v168.png`

Remaining professional gaps:

```text
asset selection is tag/orientation based, not semantic
no active-speaker diarization
no word-level filler removal
no noise reduction / speech restoration
no human/audience evaluation
no L4 unsupervised delivery
```
