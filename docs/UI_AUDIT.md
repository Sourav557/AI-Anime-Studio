# UI Audit — Round 1

Evidence captured with `tools/ui_audit.py` using Windows system fonts:

```text
docs/screenshots/ui_audit/home_1280.png
docs/screenshots/ui_audit/home_1440.png
docs/screenshots/ui_audit/home_1920.png
docs/screenshots/ui_audit/edit_1280.png
docs/screenshots/ui_audit/edit_1440.png
docs/screenshots/ui_audit/edit_1920.png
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
  Play minimum width; compact mode keeps only core controls

[P1] timeline toolbar clipped
  compact mode no longer hides Add Clip / Cut / Auto Edit
  only 6 primary commands + overflow at 1280
  Delete, Snap, Fit, zoom and track height moved to overflow

[P2] Home recent thumbnails were gradient placeholders
  real project image is now used when a selected/segment image exists

[P2] monitor transport labels clipped
  Play has a minimum width; compact mode hides Audition/Full
```

## Still open

```text
The Source Monitor is exposed from Tools → Open Source Monitor...
(it is a dialog, not a second embedded monitor).
Media panel still shows a horizontal scroll affordance.
State coverage is not complete (loading/offline/permission).
Deliver and Settings have not been re-audited.
Keyboard-only pass, 125%/150% scale, light theme and contrast measurements
are not yet captured for the new layout.
```

## Next audit round

```text
1. Source/Program monitor with shared transport and timecode
2. real recent-project thumbnails and empty states
3. remove horizontal scroll from the media panel
4. 125/150% scale and light-theme screenshots
5. keyboard-only traversal of Edit workspace
```
