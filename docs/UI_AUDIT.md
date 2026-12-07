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
light:  Home, rail, editor panels, timeline canvas and media bin render light
150%:   1280 logical at 1920x1200 stable
keyboard: 40 Tab steps, 38 unique focus targets, 2 unnamed scroll buttons
full suite: 511 passed
installed: AssembleCore112 smoke PASS
```

## Surface audit (Deliver / Settings / Shorts)

```text
fixed: pageRoot widgets now paint the themed background with WA_StyledBackground
fixed: audit tools apply build_component_qss before init_main_editor

Deliver: title, actions, status strip, metadata form and empty cover panel are usable.
Settings: themed form, readable fields, scrollable sections.
Shorts: low-density but clear empty state.

open:
  Settings checkboxes now paint a real check glyph through CheckStyle.
  Deliver cover card is capped at 300 px.
```

## Media / Script / Voice audit

```text
fixed: Media Remove is hidden when the project has no media.
fixed: Script actions split into two rows; primary row no longer clips.
fixed: Script placeholder hidden after lazy load.
fixed: Story brief side 320-380 px; checks word-wrap.
fixed: Voice activity dock hidden outside Edit; provider labels fit.
open:  Review detection remains enabled with no media.
```

## Installed-build verification

```text
v131 installed screenshot:
  installed_v131_ctrl8.png
  Assemble opens via Ctrl+8
  Program monitor shows a real frame, no Media-page ghost
  timeline, inspector and status bar render

fixed during verification:
  switch_tab(8) now calls _ensure_timeline_page()
  deleted activity panel is guarded before reparenting
  still images use the Qt monitor instead of the transparent native child
```

## End-to-end render verification

```text
voiced project: acceptance/pilot_3min.json
render:         1080x1920, 25 fps, 60.12 s
audio:          AAC 48 kHz stereo, 60.0 s, mean -17.0 dB, max -2.2 dB
narration:      speech from 0 s with 0.63-1.02 s pauses between lines
frames:         e2e_audio_5s / 30s / 55s

unvoiced project: Untitled Project.json
  412 segments, 412 narrations, 0 audio refs
  silent render is expected, not a mixer failure
```

## Open findings

```text
[P2] light theme: status bar, tabs, media bin and activity surfaces now follow tokens.

[P1] media horizontal scroll removed.

[P2] Source/Program is now an embedded two-tab monitor; Source shows the
     selected frame, Program shows the timeline.

[P2] Timeline toolbar at 1920 shows extra commands while 1280 uses overflow;
     this is intentional but should be documented/tested.

[P2] State coverage is incomplete: loading/offline/permission states.

[P2] Deliver and Settings have not been re-audited.

[P2] Keyboard traversal captured.
[P2] Contrast measured: dark 16.84/6.76/8.84, light 18.27/6.40/6.83.
[P2] Timeline populated audit: thumbnails, labels, durations and role colors are readable.
```

## Next audit round

```text
1. finish the embedded Source/Program monitor
2. finish light-theme contrast on Activity/transport
3. keyboard-only pass with focus screenshots
4. Deliver and Settings audit
5. high-contrast check
```
