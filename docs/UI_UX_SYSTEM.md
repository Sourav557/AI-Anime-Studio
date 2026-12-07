# Anime AI Studio — UI/UX System

## 0. Purpose and skill sources

This is the desktop UI/UX contract for a Windows-first professional production tool.
It is not a web dashboard, a landing page, or a card wall.

It is informed by three downloaded skill sources:

```text
skills/vendor/package/skills/desktop-router/       Desktop Taste Skills 0.1.0 (MIT)
  SKILL.md                                         router
  desktop-design-read/SKILL.md                     brief gate
  desktop-audit/SKILL.md                           evidence-based audit
  desktop-redesign/SKILL.md                        audit → implementable redesign
  desktop-native-feel/SKILL.md                     Windows/macOS platform behavior
  desktop-design-md/SKILL.md                       DESIGN.md contract

skills/vendor/dsh-ux-designer/                     dsh-ux-designer 1.0.0 (MIT)
  README.md                                        audit → directions → measure/fix

skills/vendor/ui-ux-pro-max/                       UI UX Pro Max (MIT)
  src/ui-ux-pro-max/scripts/search.py              product/style/color/type/UX data
```

Rules for future agents:

```text
Read docs/UI_UX_SYSTEM.md and the Desktop Read before changing UI.
Use desktop-router as the entry point; do not apply macOS Liquid Glass rules to Windows.
Use ui-ux-pro-max search data as evidence, not as a style mandate.
Do not claim a UI change is verified without runtime screenshots and keyboard checks.
```

The `dsh-ux-designer` HTML/CSS toolchain is not the implementation target. Its useful
process — audit, 2–3 directions, build from tokens, measure and fix at most three rounds —
is adopted for this PySide6 desktop app.

## 1. Desktop Read (brief gate)

```text
platform:              Windows
platform_depth:        Windows-first
app_archetype:         editor workbench / creative production tool
user_role:             creator, editor, recap producer
session_context:       long editing sessions, frequent workspace switching
density:               dense editor, standard home/settings
primary_interaction:   mouse + keyboard, multi-pane, drag-and-drop timeline
evidence_target:       current Qt source, installed screenshots, acceptance captures
target_surface:        primary window, inspector, dialogs, settings
design_thesis:         a calm control room for finishing an episode, not a SaaS dashboard
anti_pattern:          hero cards, fake stats, huge empty margins, web toast/modal patterns
main_risks:
  - information architecture duplication
  - toolbar clipping at 1280 px
  - AI activity competing with the edit surface
  - state coverage (empty/loading/error/offline) missing
  - density drift between home and editor
next_routes:
  - desktop-audit
  - desktop-redesign
  - desktop-native-feel
  - desktop-design-md
```

Audit evidence status:

```text
code read:       available
screenshots:     docs/screenshots/ui_audit at 1280/1440/1920
runtime capture: captured for round 1
keyboard test:   still required before completion
```

## 2. Preliminary audit findings

Round 1 evidence and fixes are recorded in [UI_AUDIT.md](UI_AUDIT.md).

Carried from the existing plan; revalidate with a runtime capture before closing them.
Every item needs evidence, impact and a minimum fix.

```text
[P1] information_architecture: left pipeline rail and workspace tabs duplicate navigation
  evidence: MainWindow tabs + pipeline rail in current Qt source
  impact: two sources of truth; users lose place during long sessions
  minimum_fix: one navigation owner; tabs become workspace modes, not pages

[P1] layout: editor packs media + monitor + inspector + activity
  evidence: current editor layout and screenshots
  impact: monitor and timeline lose space; AI competes with the edit
  minimum_fix: activity becomes Inspector tab or bottom drawer; never a third right column

[P1] layout: no Source / Program monitor distinction
  evidence: single preview surface in current editor
  impact: professional trim/insert workflow is impossible to read
  minimum_fix: Program monitor plus an explicit Source Monitor dialog entry

[P1] toolbar: too many equal-weight actions at 1280 px
  evidence: existing compact toolbar and 1280 captures
  impact: labels clip, primary action is unclear
  minimum_fix: 6 visible commands max; overflow menu; one primary Export

[P2] state_coverage: empty/loading/error/offline/dirty states are inconsistent
  evidence: code paths vary by page
  impact: UI looks like a demo when real jobs fail
  minimum_fix: shared state component + per-surface state matrix

[P2] density: home is spacious while editor is cramped
  evidence: current screenshots
  impact: no stable spatial model between workspaces
  minimum_fix: density tokens: home standard, editor dense, control-room tables
```

Preserve:

```text
native Windows title bar and caption buttons
existing project/media/script/voice/edit/deliver object model
timeline direct manipulation
preview + transport + timecode
command palette and shortcuts
recovery and undo paths
```

Do not change:

```text
core editing commands and data semantics
platform shortcuts
media/project file format
existing saved workspaces without migration
```

## 3. Design thesis and direction

```text
Thesis:
  Anime AI Studio should feel like a professional finishing tool:
  dense where decisions happen, quiet where reading happens,
  and explicit about every AI action.

Reference qualities:
  Adobe Spectrum-style token discipline and dense creative controls
  DaVinci Resolve/Premiere information architecture, not their visuals
  Windows Fluent behavior: real caption buttons, menus, shortcuts, focus

Not:
  a Web dashboard, a card grid, a hero page, glass everywhere,
  a neon AI toy, or a responsive marketing site
```

UI UX Pro Max data selection:

```text
product family:      Short Video Editor + AI-native creative tool
style reference:     Spectrum design system / dense professional tool
secondary reference: dark OLED editor + restrained motion
palette:             keep violet as product accent; add timeline track accents
typography:          Segoe UI Variable; Inter fallback; 14 px body minimum
anti-patterns:       card wall, oversized hero, purple-painted rows,
                     fake stats, decorative gradients, web-style toasts
```

## 4. Information architecture

### Global shell

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Project · Sequence   Undo/Redo   Saved   Command palette   Export    │
├────┬─────────────────────────────────────────────────────────────────┤
│    │                                                                 │
│ N  │                     Active workspace                            │
│ A  │                                                                 │
│ V  │                                                                 │
├────┴─────────────────────────────────────────────────────────────────┤
│ Media online · cache · audio · render queue · version · sync state   │
└──────────────────────────────────────────────────────────────────────┘
```

### Left navigation rail

```text
Home
Media
Script
Voice
Edit
Deliver
Settings
```

Rules:

```text
one selected state, never duplicated by workspace tabs inside the page
collapsible to icons at narrow widths
keyboard reachable; Ctrl+1..7 jumps to workspaces
```

### Workspaces

```text
Edit       source/program monitor + inspector + timeline
Script     beats, narration, story brief, continuity
Voice      voice library, auditions, language, narrator
Deliver    export queue, SEO, thumbnails, shorts
Media      ingest, bins, asset board
Home       projects, workflows, recovery
Settings   providers, storage, accessibility, diagnostics
```

## 5. Editor workspace

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Edit · Sequence 01 · 1080p · Quality 1/2 · Saved · Export            │
├───────────────┬──────────────────────────────────────┬───────────────┤
│ Media Browser │ Source / Program Monitor             │ Inspector     │
│ 280–340 px    │ black matte · transport · timecode   │ 300–360 px    │
│               │                                      │ Clip Effects  │
│ bins/search   │                                      │ Audio AI Info │
├───────────────┴──────────────────────────────────────┴───────────────┤
│ Timeline: selection · cut · ripple · snap · zoom · add · overflow     │
│ ruler                                                                 │
│ V2                                                                    │
│ V1                                                                    │
│ A1 narration                                                          │
│ A2 music                                                              │
└──────────────────────────────────────────────────────────────────────┘
```

Rules:

```text
Timeline height 38–45% of window, resizable
Media/Inspector resizable and collapsible; widths persist per workspace
Activity/AI queue lives in Inspector tab or bottom drawer
Monitor fixed aspect with black matte; no stretch
Toolbar maximum 6 visible commands; everything else in overflow
No button may clip at 1280 px
One primary action per surface: Export in Deliver/Edit header
```

Breakpoints:

```text
>= 1600  media 320 + inspector 340 + activity tab
1366–1599 media 280 + inspector 320; activity collapsed
1280–1365 media 240 + inspector overlay; secondary actions in overflow
< 1280  single-panel modes: Media / Monitor / Timeline
```

Minimum window: 1280 × 800. Test at 100%, 125%, 150% UI scale.

## 6. Tokens

### Spacing

```text
4   icon/text inner gap
8   control gap
12  panel inner padding
16  panel gap
24  section gap
32  page margin
```

Use an 8 px grid. Set spacing explicitly on every Qt layout; do not rely on Qt defaults.

### Type

```text
Display   26/32 semibold
Title     20/26 semibold
Section   14/20 semibold
Body      14/20 regular
Label     13/18 medium
Caption   12/16 regular
Timecode  12/16 tabular/monospace
Table row 14/20
```

Body text is 14 px minimum. Use Segoe UI Variable; Inter fallback. No hero-scale type in
the workbench. Numeric timecode uses tabular figures.

### Color

```text
bg.app          #0B0D12
bg.panel        #12151C
bg.elevated     #181C25
bg.input        #0F1218
border          #252B36
border.strong   #343C4A
text.primary    #E8EAF0
text.secondary  #A7AFBE
text.muted      #7D8797
accent          #7C5CFF
accent.hover    #8F74FF
info            #22D3EE
success         #34D399
warning         #FBBF24
danger          #F87171
```

Rules:

```text
accent is selection and primary action only
timeline clip roles get distinct track accents, not one purple wash
semantic colors never replaced by brand color
body text contrast >= 4.5:1; large text/UI >= 3:1
light theme must preserve the same semantics, not simply invert
```

### Radius, elevation, controls

```text
radius 4 inputs / 6 cards / 8 panels / 12 dialogs
shadow only for menus/dialogs/popovers
control height 28 compact / 32 standard / 36 primary
icon 16 default / 20 toolbar
focus ring 2 px accent, 2 px offset, always visible
disabled: 40% opacity + explanatory tooltip, not opacity alone
```

## 7. Component and state rules

### Required states per surface

```text
hover
focus-visible
selected (persistent)
active (pressed/executing)
disabled + reason
loading (inline, cancellable if > 2 s)
empty (object-specific next action)
error (what happened, next step, retry)
success (inline confirmation)
dirty (unsaved)
offline / reconnecting
permission denied
```

No state may be represented by color alone.

### Buttons and commands

```text
Primary: one per surface
Secondary: neutral surface
Ghost: toolbar/icon command
Danger: destructive only, separated
Every icon has tooltip + accessible name
Menu, toolbar and command palette use the same name, shortcut and disabled rule
```

### Timeline

```text
track height 48 default / 64 expanded
clip label visible if width > 72 px
waveform under label
selection 2 px accent border + subtle fill
trim handles 6 px, hover-visible
snap guide 1 px cyan
playhead 2 px white/accent
ruler minor 1 s, major 5 s
```

### Monitor

```text
Source / Program tabs
black matte, safe-area toggle
quality Full / 1/2 / 1/4
large tabular timecode
centered transport; audio meter beside it
```

### Inspector

```text
tabs: Clip · Effects · Audio · AI · Info
sticky header with object name + duration
sections collapsed except primary
max 6 controls per section
AI queue as a tab, never a permanent third column
```

### Dialogs

```text
max width 520
one primary action
destructive action separated
Esc cancels; Enter confirms only for non-destructive default
no nested scroll unless unavoidable
```

## 8. Keyboard map

```text
Ctrl+1..7        switch workspace
Ctrl+K           command palette
Ctrl+Z / Ctrl+Y  undo / redo
Space            play/pause
J / K / L        reverse / pause / forward
I / O            mark in / out
S                split at playhead
Delete           ripple delete selected
Ctrl+S           save
Ctrl+Shift+S     save as
Ctrl+E           export
Esc              cancel current tool/dialog
Tab / Shift+Tab  traverse controls
Arrow keys       move selection; Shift extends range
```

Rules:

```text
focus returns to the invoking control after a dialog/popover closes
no keyboard trap
shortcut hints appear in tooltips/menus
```

## 9. AI UX

```text
intent → plan → preview → apply selected steps → undoable commands
```

Rules:

```text
never block the editor with a modal progress dialog
never upload without explicit consent
never hide cost or provider
never apply an AI edit without preview
always keep before/after
every AI job has status, progress, cancel, error and retry
```

## 10. Accessibility and polish

```text
keyboard path for every action
visible focus ring
contrast >= 4.5:1 body, 3:1 UI
UI scale 100/125/150%
reduced motion respected
screen-reader names on icon buttons
no color-only status
minimum hit target 28 px desktop, 36 px primary
light/dark/high-contrast verified
```

## 11. Redesign drivers and implementation order

Drivers:

```text
1. one navigation owner
2. editor surface rebalance
3. Source/Program monitor
4. toolbar hierarchy + overflow
5. shared state coverage
6. density and typography calibration
7. Windows-native behavior and focus
```

Order:

```text
1. Inventory and audit (screens, objects, commands, states, shortcuts)
2. Layout and navigation
3. Component mapping and command consistency
4. State coverage
5. Interaction and keyboard feel
6. Visual pass (type, spacing, surface, accent, icons, microcopy)
7. Verification at 1280/1440/1920, 100/125/150%, light/dark
```

Do not start with colors or a component library. Do not delete a working workflow to make a
layout look simpler.

## 12. Phased plan

### UI-0 — Foundation and shell (1 week)

```text
tokens and QSS
window title/caption behavior
global header
left rail
status bar
responsive shell
```

Exit:

```text
1280 px shell has no clipping
one selected navigation state
light/dark tokens load
```

### UI-1 — Home and recovery (1 week)

```text
new/open/import
recent projects with real thumbnails
recovery banner only when needed
workflow entry points
```

Exit:

```text
0/1/10 recent projects usable
empty and recovery states verified
no marketing paragraph in the workbench
```

### UI-2 — Editor structure (2 weeks)

```text
media / monitor / inspector / timeline
source/program modes
splitters and persisted widths
toolbar overflow
workspace switcher
```

Exit:

```text
1280 and 1920 layouts stable
no horizontal scroll
activity not a third column
```

### UI-3 — Timeline (2 weeks)

```text
track heights
clip labels and role colors
waveform placement
selection/trim/snap
zoom
keyboard edit path
```

Exit:

```text
100+ clips usable
selection/focus/active distinct
no clipped labels at 100% zoom
```

### UI-4 — Inspector and AI (2 weeks)

```text
tabs
AI queue
plan preview
undo/cost
before/after
```

Exit:

```text
AI job never blocks editing
cancel/retry/error verified
every applied step undoable
```

### UI-5 — Deliver and settings (1 week)

```text
export queue
presets
thumbnails/shorts/SEO
provider/storage/accessibility settings
```

Exit:

```text
queue states: empty/queued/running/done/failed
settings keyboard reachable
```

### UI-6 — Verification (2 weeks)

```text
1280/1440/1920 screenshots
100/125/150% scale
light/dark/high contrast
keyboard-only pass
real data 0/1/10/100+
installed-build review
```

Exit:

```text
no P0/P1 audit finding open
QA checklist below passes
```

### UI-7 — Measure-and-fix round (max 3)

Adopt the dsh-ux-designer discipline for Qt:

```text
1. capture the real window at target size
2. measure the failure (width, overlap, contrast, focus, state)
3. change the smallest thing
4. recapture; stop after three rounds or when the metric passes
```

## 13. QA gates

Every UI delivery must provide:

```text
[ ] Desktop Read referenced
[ ] screenshots at 1280, 1440, 1920
[ ] 100%, 125%, 150% scaling
[ ] light and dark theme
[ ] keyboard-only pass (Tab, arrows, Enter, Space, Esc)
[ ] focus visible on every control
[ ] contrast measured >= 4.5:1 body / 3:1 UI
[ ] 0/1/10/100+ records
[ ] long names, paths, errors, offline, loading
[ ] no clipped controls/labels
[ ] no more than one primary action
[ ] AI progress non-modal and cancellable
[ ] installed build reviewed, not only source
```

Evidence is a screenshot, measurement, or runtime step. “Looks good” is not evidence.

## 14. Definition of done

```text
The workbench feels like a desktop production tool, not a website.
The editor is usable at 1280 px without clipping.
Every command has one name, one shortcut and one disabled rule.
Every surface has empty/loading/error/disabled/selected/focus states.
Every AI action is previewable, cancellable and undoable.
Every claimed UI result has installed-build evidence.
```

## 15. Skill use contract for future agents

```text
Before UI work:
  read docs/UI_UX_SYSTEM.md
  read desktop-design-read and produce/refresh the Desktop Read

For audit:
  read desktop-audit
  output P0/P1/P2 with evidence, impact, minimum_fix and limits

For redesign:
  read desktop-redesign
  preserve product semantics, list redesign drivers, order work

For platform feel:
  read desktop-native-feel
  Windows-first; do not apply macOS material rules to Windows

For verification:
  read desktop-qa
  use screenshots + measurements, not opinion

For design data:
  python skills/vendor/ui-ux-pro-max/src/ui-ux-pro-max/scripts/search.py \
    "<query>" --domain <product|style|color|typography|ux> \
    [--stack pyside6-qss]
```

This plan supersedes earlier UI plans. Implementation may start at UI-0 only after the
Desktop Read and audit evidence are refreshed against the current installed build.

## 16. Implementation status

UI-0 through UI-7 are implemented for the Windows desktop app:

```text
UI-0  tokenized shell, rail, status bar, themed pages
UI-1  compact Home, real project thumbnails, recovery path
UI-2  media / Program-Source monitor / Inspector / Timeline layout
UI-3  track heights, clip thumbnails/labels/durations, role colors
UI-4  five Inspector tabs + Activity, AI plan/undo surfaces
UI-5  Deliver, Settings, Shorts, Thumbnails, Diagnostics audited
UI-6  keyboard names, focus report, contrast, 125/150% captures
UI-7  measure-and-fix rounds with before/after screenshots
```

Evidence:

```text
docs/UI_AUDIT.md
docs/screenshots/ui_audit/ (1280, 1440, 1920, light, 125, 150)
acceptance/ui_keyboard.json
acceptance/ui_contrast.json
installed: E:\Anime AI Studio Builds\AssembleCore119
full suite: 511 passed
```

Residual polish (does not block the phase contract):

```text
Source mode shows the selected frame; it is not a full second transport.
Light theme Activity/transport inline colors need a final contrast pass.
```

`rgba(255,255,255,0.08)` borders remain low-contrast decoration only; they are not
used for text.
