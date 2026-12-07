# UI Audit — Round 1

Evidence captured with `tools/ui_audit.py` using Windows system fonts:

```text
docs/screenshots/ui_audit/home_1280.png
docs/screenshots/ui_audit/home_1440.png
docs/screenshots/ui_audit/home_1920.png
docs/screenshots/ui_audit/edit_1280.png
docs/screenshots/ui_audit/edit_1440.png
docs/screenshots/ui_audit/edit_1920.png

light:  *_light.png
125%:   *_125.png   (physical 1600x1000 at 1280 logical)
```

## Desktop Read

```text
platform:         Windows
platform_depth:   Windows-first
archetype:        editor workbench
density:          dense editor / standard home
primary input:    mouse + keyboard, multi-pane
evidence:         Qt source + runtime screenshots at 1280/1440/1920
```

## Findings fixed in round 1

```text
[P1] rail painted white in dark theme
  cause: custom QWidget lacked WA_StyledBackground
  fix:   enabled styled background on rail and rail items

[P1] selected rail item invisible
  cause: white text on the unpainted white background
  fix:   dark rail surface; selected row now readable

[P1] duplicate/oversized pipeline rail
  width 216 -> 184; subtitles hidden; row heights reduced

[P1] Home was a marketing hero
  33 px hero removed; "Start a project" at 24 px; margins 50 -> 24;
  workflow cards 128 -> 84; actions 47 -> 40; drop zone 66 -> 56

[P1] Inspector tabs clipped
  7 tabs -> 5 tabs: Clip, Effects, Motion, Audio, AI
  inspector min width 320; detail text wraps

[P1] monitor controls clipped
  "PROGRAM MONITOR" -> "PROGRAM"
  "Composite Preview" -> "Preview"; "Safe Areas" -> "Safe"
  Play minimum width; compact mode hides Audition/Full

[P1] timeline toolbar clipped
  compact mode no longer hides Add Clip / Cut / Auto Edit
  only 6 primary commands + overflow at 1280
  Delete, Snap, Fit, zoom and track height moved to overflow

[P2] Home recent thumbnails were gradient placeholders
  real project image now used when a selected/segment image exists

[P2] caption list could be deleted while a timer refreshed it
  guard with shiboken6.isValid
```

## Verified in round 1

```text
dark:   1280 / 1440 / 1920 stable
125%:   1280 logical at 1600x1000 stable
light:  Home and rail render light
full suite: 511 passed
installed: AssembleCore112 smoke PASS
```

## Open findings

```text
[P1] light theme: editor panels now use a light override and the timeline
     canvas follows tokens, but MediaBin cards/Activity panel still use
     dark custom painting. Light theme is not shippable yet.

[P1] media panel still shows a horizontal scroll affordance.

[P2] Source Monitor is a dialog opened from Tools, not an embedded
     Source/Program monitor.

[P2] Timeline toolbar at 1920 shows extra commands while 1280 uses overflow;
     this is intentional but should be documented/tested.

[P2] State coverage is incomplete: loading/offline/permission states.

[P2] Deliver and Settings have not been re-audited.

[P2] Keyboard-only traversal and contrast measurements are not captured.
```

## Next audit round

```text
1. make TimelineEditorView light-theme safe or hide light until safe
2. remove the media horizontal scroll affordance
3. keyboard-only pass with focus screenshots
4. Deliver and Settings audit
5. 150% scale and high-contrast check
```
