# Auto Edit Test Report

Date: 2026-12-08
Build: `AssembleCore159`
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
