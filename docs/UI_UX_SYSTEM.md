# Anime AI Studio — UI/UX System

## 1. Design Goal

The app must feel like a professional desktop production tool, not a beta dashboard.

```text
Calm        generous spacing, clear hierarchy
Fast        one primary action per context
Predictable stable panels, no jumping layout
Reversible  every AI action previewable and undoable
Legible     timecode, media and status always readable
```

Reference quality bar: DaVinci Resolve, Premiere Pro, Final Cut Pro, CapCut Desktop.
Do not copy their visuals. Copy their **information architecture and interaction
discipline**.

## 2. Current Problems

```text
1. Too many columns at once
   pipeline rail + media + monitor + inspector + activity

2. Duplicate navigation
   left pipeline rail and workspace tabs both switch pages

3. Compact toolbar
   Add/Cut/Auto/Delete/Tools/Zoom all fight for one row; labels clip at 1280

4. AI competes with inspector
   activity panel takes horizontal space from the actual edit

5. Inconsistent density
   home is spacious, editor is cramped

6. Weak primary hierarchy
   many equal-weight buttons; no clear “current task”

7. No source/program distinction
   monitor has one mode; professional editing needs Source and Program

8. No workspace presets
   Edit, Audio, Color, Deliver layouts are not separated
```

## 3. New Information Architecture

### Global shell

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Project switcher   Undo/Redo   Saved   Command palette   Export      │
├────┬─────────────────────────────────────────────────────────────────┤
│    │                                                                 │
│ N  │                     Active workspace                            │
│ A  │                                                                 │
│ V  │                                                                 │
│    │                                                                 │
├────┴─────────────────────────────────────────────────────────────────┤
│ Status: media online · cache · audio · render queue · version       │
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
icon + label
one selected state
collapsible to icons
never duplicates workspace tabs inside a page
```

### Workspaces

```text
Edit       media + monitor + inspector + timeline
Script     beats, narration, story brief, continuity
Voice      voice library, auditions, language, narrator
Deliver    export, queue, SEO, thumbnails, shorts
Media      ingest, bins, asset board
```

The user changes workspace at the top, not by opening a different page with a
different layout.

## 4. Editor Workspace Layout

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Workspace: Edit     Sequence: Scene 01     Quality: 1/2    Export    │
├───────────────┬──────────────────────────────────────┬───────────────┤
│ Media Browser │ Program Monitor                      │ Inspector     │
│ 280–360 px    │ 16:9 / 9:16 canvas                   │ 300–360 px    │
│               │ transport + timecode                 │ Clip / Effects│
│ bins          │                                      │ Audio / AI    │
│ search        │                                      │               │
├───────────────┴──────────────────────────────────────┴───────────────┤
│ Timeline                                                              │
│ toolbar: selection · cut · ripple · snapping · zoom · add · overflow  │
│ ruler                                                                 │
│ V2                                                                     │
│ V1                                                                     │
│ A1 narration                                                          │
│ A2 music                                                              │
└──────────────────────────────────────────────────────────────────────┘
```

Rules:

```text
Timeline height: 38–45% of window
Media and Inspector: resizable, collapsible
Activity/AI queue: tab in Inspector or bottom drawer, not a third right column
Monitor keeps a fixed aspect ratio with black matte
No toolbar button may clip; overflow into “More”
```

### Responsive breakpoints

```text
>= 1600 px  media 320 + inspector 340 + activity dock tab
1366–1599   media 280 + inspector 320, hide activity
1280–1365   media 240 + inspector overlay, secondary actions in overflow
< 1280      single-panel modes: Media / Monitor / Timeline
```

Minimum supported window: **1280 × 800**.

## 5. Home Redesign

```text
┌──────────────────────────────────────────────────────────────┐
│ New project      Open project      Import media              │
├──────────────────────────────────────────────────────────────┤
│ Continue editing                                             │
│  [project card] [project card] [project card]                │
├──────────────────────────────────────────────────────────────┤
│ Start from a workflow                                        │
│  Video recap · Comic recap · Shorts · Chapter to episode     │
├──────────────────────────────────────────────────────────────┤
│ Recent media · Recovery · Learn                              │
└──────────────────────────────────────────────────────────────┘
```

Rules:

```text
Hero copy smaller; actions above the fold
Recent projects show real thumbnails, duration, last edit, status
Recovery banner only when a recovery exists
No marketing paragraph inside the working app
```

## 6. Design Tokens

### Spacing

```text
4   inner icon gap
8   control gap
12  panel inner padding
16  panel gap
24  section gap
32  page margin
```

Use an 8 px grid. No arbitrary 3/5/7 px margins except borders.

### Type

```text
Display   28/34  semibold
Title     20/26  semibold
Section   14/20  semibold
Body      13/18  regular
Label     12/16  medium
Caption   11/14  regular
Timecode  12/16  tabular/monospace
```

Font: Segoe UI Variable on Windows, Inter fallback.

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

Accent is for selection and primary action only. Do not paint whole rows purple.

### Radius and elevation

```text
4  inputs, small buttons
6  cards, menu items
8  panels
12 dialogs
shadow only on menus/dialogs, not panels
```

### Controls

```text
height 28 compact / 32 standard / 36 primary
icon 16 default, 20 toolbar
focus ring 2 px accent with 2 px offset
disabled 40% opacity
```

## 7. Component Rules

### Buttons

```text
Primary: one per surface
Secondary: neutral surface
Ghost: icon/text in toolbars
Danger: destructive only
```

No emoji in production chrome. Use the icon set.

### Timeline

```text
track height 48 default / 64 expanded
clip label always visible if width > 72 px
waveform under label, not over text
selection: 2 px accent border + subtle fill
trim handles 6 px, visible on hover
snapping guide 1 px cyan
playhead 2 px white/accent
ruler major every 5 s, minor 1 s
```

### Monitor

```text
black matte
safe-area toggle
quality selector Full / 1/2 / 1/4
timecode large and tabular
transport centered
audio meter beside transport
```

### Inspector

```text
tabs: Clip · Effects · Audio · AI · Info
sticky header with clip name and duration
sections collapsed by default except primary
no more than 6 controls per section
```

### AI Activity

```text
lives in Inspector tab or bottom drawer
each job: status, progress, cost, cancel
each agent plan: steps with preview and undo
never a permanent third column
```

### Dialogs

```text
max width 520
one primary action
destructive action separated
no nested scrolling unless necessary
```

## 8. AI UX

```text
User intent
→ agent proposes a plan
→ each step has preview, cost, confidence
→ user applies selected steps
→ every step is an undoable command
```

Rules:

```text
Never block the editor with a modal progress dialog
Never upload without explicit consent
Never hide cost
Never apply an AI edit without a preview
Always keep a before/after toggle
```

## 9. Onboarding

```text
First launch:
  1. choose workflow
  2. import media or sample
  3. guided first cut
  4. export

No long marketing tour.
Contextual tips only at the moment of need.
```

## 10. Accessibility and Polish

```text
keyboard navigation for every action
visible focus
contrast >= 4.5:1 for body text
UI scale 100/125/150%
reduced motion setting
screen-reader names on icon buttons
no color-only status
```

## 11. Implementation Plan

### UI-0 — Tokens and shell (1 week)

```text
spacing/type/color tokens
top bar
left navigation
status bar
responsive rules
```

### UI-1 — Home (1 week)

```text
recent projects
new/open/import
recovery banner
workflow cards
```

### UI-2 — Editor layout (2 weeks)

```text
media / monitor / inspector / timeline
resizable splitters
overflow toolbar
workspace switcher
```

### UI-3 — Timeline polish (2 weeks)

```text
track heights
clip labels
waveform
selection/trim/snap
zoom
```

### UI-4 — Inspector and AI (2 weeks)

```text
tabs
AI activity
agent plan preview
undo/cost
```

### UI-5 — Deliver and settings (1 week)

```text
export queue
presets
thumbnails/shorts/SEO
settings
```

### UI-6 — Polish and validation (2 weeks)

```text
1280/1440/1920 screenshots
keyboard-only pass
contrast pass
installed-build review
```

Total: roughly **9–10 weeks** for one UI engineer.

## 12. Definition of Done

```text
No clipped controls at 1280 px
No page with more than one primary action
No horizontal scrolling from panel crowding
Timeline readable at 100% zoom
All AI progress non-modal
Every icon has a tooltip and accessible name
Installed app reviewed at 1280, 1440 and 1920
```
