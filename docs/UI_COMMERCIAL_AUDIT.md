# Commercial UI Audit and Redesign Direction

Date: 2026-11-18
Build reviewed: installed Assemble Core 1.1.0

![Current editor](screenshots/current_editor_1.1.0.png)

## P0 pass applied

![Unified Studio 1.1.1](screenshots/unified_studio_1.1.1.png)

Implemented in the 1.1.1 build:

```text
Single global Studio header
Removed duplicate editor header
Global Agent and Export actions
Agent is now a reusable right-side dock, not a modal
Visible project name field in the global header
Media library scrolls vertically at short heights
Inspector collapses below 1250px editor width
1280x720 responsive layout
Home templates now pre-fill type, resolution, FPS, quality and description
Auto caption policy detects burned-in source text
Fixed clipped V-/V+ track controls
Moved secondary timeline actions into Tools
Raised persistent editor text to 12–13px
Replaced pure black with graphite surfaces
Added explicit panel borders and elevation
Strengthened project badge and save badge
Increased brand, rail and status typography
```

## Verdict

The editor is functional and has real professional features. It does **not yet
look like a product a customer would pay for without a demo**.

Current impression:

```text
Capable engineering tool with a developer-facing shell.
```

Target impression:

```text
A focused, premium anime/comic production suite.
```

The gap is not feature count. It is hierarchy, spacing, typography, state
clarity, responsive layout, and brand cohesion.

At 1280x720:

![Studio at 1280](screenshots/studio_1280.png)

## Scorecard against commercial editors

| Area | CapCut | Resolve | Premiere | Filmora | Descript | Canva | Assemble Core |
|---|---|---|---|---|---|---|---|
| First-run clarity | 9 | 6 | 6 | 9 | 9 | 9 | 5 |
| Timeline readability | 9 | 9 | 9 | 8 | 6 | 5 | 6 |
| Panel hierarchy | 8 | 10 | 9 | 8 | 8 | 9 | 6 |
| Typography | 8 | 8 | 8 | 8 | 9 | 9 | 5 |
| Color/contrast | 8 | 9 | 8 | 7 | 8 | 10 | 6 |
| Icon consistency | 8 | 9 | 8 | 8 | 8 | 9 | 5 |
| Empty states | 8 | 6 | 6 | 8 | 8 | 9 | 4 |
| Responsive layout | 8 | 6 | 6 | 7 | 8 | 9 | 5 |
| Agent/AI integration | 6 | 5 | 5 | 5 | 9 | 7 | 7 |
| Product/brand polish | 9 | 9 | 8 | 8 | 9 | 10 | 5 |

### What mature products do better

**CapCut**

```text
Timeline-first layout
Large media tiles
Icon + label tool groups
One obvious primary action
Templates and onboarding
Clean dark surface, not pure black
```

**DaVinci Resolve**

```text
Strict page hierarchy
Consistent panel chrome
Dense but never ambiguous
Professional typography and spacing
```

**Premiere Pro**

```text
Panel docking
Workspace modes
Clear monitor/timeline relationship
Standard editing iconography
```

**Filmora**

```text
Friendly onboarding
Large visual cards
Tooltips and guided actions
```

**Descript**

```text
Content-first typography
Simple side panels
AI feels integrated, not bolted on
```

## What is wrong with the current UI

### 1. The header is overcrowded and flat

At 1699×1071 the top row contains:

```text
Untitled  Saved  Edit Color Audio Delivery  1080x1920 30fps
Focus  Help  Undo  Redo  Apply  Agent  Export Video
```

Problems:

- Every control has similar visual weight.
- **Export** is the primary action but does not dominate.
- Undo/Redo/Apply sit in the same row as workspace tabs.
- The project title is tiny.
- The header will overflow at 1280×720.

### 2. Track zoom controls clip

The `V-` / `V+` buttons are cramped and render as ambiguous slashes at normal
size. This is a concrete visual defect.

### 3. Typography is too small

Observed:

```text
10–11px labels
small toolbar text
low-contrast muted labels
```

Commercial editors use at least 12–13px for persistent UI text. The current UI
reads as dense engineering UI, not a creative tool.

### 4. Too much pure black and too little elevation

The editor uses near-black surfaces with thin borders everywhere. Panels do not
separate clearly. There is little depth hierarchy:

```text
window < panel < card < control
```

### 5. Empty states are not selling the product

The media panel, monitor and inspector show large empty areas with small text.
A new user sees a blank workspace and a huge empty program monitor.

### 6. The inspector has weak hierarchy

The empty inspector shows one giant `Keyframe Curves...` button. It should show
contextual tools grouped by:

```text
Edit
Motion
Effects
Audio
Captions
```

### 7. The editor does not share the pipeline shell

The pipeline has a Stage Rail, top bar and activity panel. The editor has its
own File/Help header and workspace tabs. The product looks like two applications
stitched together.

### 8. The agent is a modal dialog

A paid AI feature should be a persistent panel with plan cards and diffs, not a
dialog that hides the timeline.

### 9. No responsive strategy

The current layout was captured at 1699px. There is no evidence it works at:

```text
1280×720
1366×768
1440×900
1920×1080
125% / 150% Windows scaling
```

### 10. No brand language

There is no consistent:

```text
logo lockup
product name in the editor
accent hierarchy
icon family
motion language
onboarding story
```

## Redesign direction

### Product personality

```text
Focused
Cinematic
Fast
Technical but approachable
For anime/comic creators, not corporate video teams
```

### Visual language

```text
Dark graphite, not pure black
Violet primary accent
Cyan secondary accent
Warm amber for warnings
Rounded 8–10px panels
Subtle depth, thin borders, no noise
```

Suggested tokens:

```text
background      #0B0D12
panel           #12151D
panel raised    #181C26
hover           #202635
border          #2A3040
text            #F2F5FA
muted           #9AA4B2
accent          #7C5CFF
accent hover    #9279FF
cyan            #22D3EE
success         #34D399
warning         #FBBF24
danger          #F87171
```

Typography:

```text
UI font:      Inter / Segoe UI Variable
Body:        13px
Secondary:   12px
Caption:     11px
Panel title: 15px semibold
Page title:  24px bold
Timecode:    13px tabular
```

Never go below 11px for persistent UI text.

## Layout target

### 1440×900 baseline

```text
┌─────────────────────────────────────────────────────────────┐
│ Header 56px: logo | project | saved | workspace | Export     │
├──────┬──────────────────────────────────────┬───────────────┤
│ Rail │ Program Monitor                      │ Inspector /   │
│ 220  │ 16:9 or 9:16, centered               │ Agent         │
│      │ transport + meters                    │ 320px         │
├──────┴──────────────────────────────────────┴───────────────┤
│ Timeline 38–42% height                                      │
│ toolbar grouped: Add | Edit | Text | Audio | View | Export  │
└─────────────────────────────────────────────────────────────┘
```

### Responsive rules

```text
< 1280: collapse inspector to tabs; rail becomes icons
< 1100: hide activity; timeline toolbar overflows into menu
125–200% DPI: no clipped labels; test at each
```

## Timeline redesign

```text
V1  ── thumbnail clip ── waveform/transition badges
O1  ── overlay thumbnails
A1  ── waveform + bus color
C1  ── caption blocks with readable text
```

Improvements:

```text
64px minimum track height
repeating thumbnails
audio waveform
clear trim handles
clip name + duration
transition and effect badges
playhead with time ruler
snap guides
contextual toolbar on selection
audio meters
```

## Header redesign

Single header:

```text
[Logo] Anime AI Studio   Project: Episode 1   Saved
Edit  Color  Audio  Deliver
                                  [Undo] [Redo] [Agent] [Export]
```

Rules:

```text
one primary button
one project title
one save state
workspace tabs centered
secondary actions in icon buttons or menus
```

## Home templates

The three Home cards are real presets, not type shortcuts:

```text
60s anime
  vertical 1080x1920, 30 fps, Standard, fast pacing, 60s target

Comic chapter
  vertical 1080x1920, 30 fps, Standard, balanced pacing, 90s target

Vertical short
  vertical 1080x1920, 30 fps, Standard, fast pacing, 30s target
```

Choosing one opens New Project with name, type, resolution, FPS, quality and
description already filled.

## Home screen redesign

```text
Continue project
New video recap
New comic recap
New short
Import media
Start from template
Recent projects with real thumbnails
Sample project
```

The first screen should sell the workflow:

```text
Episode → Story → Voice → Edit → Deliver
```

## Agent panel redesign

```text
Right dock tab: Inspector | Agent | History
Agent:
  style profile
  prompt box
  plan cards
  diff list
  preview
  Apply / Undo
  Autopilot toggle
```

No modal for the main agent workflow.

## Onboarding

```text
Sample project that opens in one click
30-second tour
Tooltip tour on first edit
Clear API-key optional state
“Create a 60-second recap” template
```

## What must be fixed before selling

### P0 — Visible defects

```text
V-/V+ clipping
header overflow at 1280
text below 11px
blue/violet inconsistency
agent modal only
project title too small
empty inspector hierarchy
```

### P1 — Professional polish

```text
consistent icon set
panel elevation
timeline density
empty-state illustrations
responsive breakpoints
DPI testing
```

### P2 — Sales readiness

```text
brand identity and logo lockup
website screenshots
demo video
template gallery
sample project
EULA/About/update screens
clean installer experience
```

## Honest position

```text
Feature depth:      7/10
Visual design:      5/10
First-run experience: 4/10
Sellability today:  4/10
Sellability after UI pass: 8/10
```

The fastest route to a sellable product is **not more features**. It is:

1. One shell.
2. One header.
3. One timeline.
4. One agent panel.
5. Professional type and spacing.
6. A sample project that shows the workflow.

That changes the product from “impressive prototype” to “software a creator would
pay for.”
