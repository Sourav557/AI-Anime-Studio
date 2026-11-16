# Product and UI Gap Audit

Date: 2026-11-16
Scope: current Assemble Core 1.1.0 UI and workflow, compared with general
editors and AI recap/repurposing tools.

This is a product judgment based on the repository screenshots, the live build,
and the documented feature set. It is not a lab benchmark.

## Verdict

Assemble Core is a credible **anime/comic recap production pipeline** with a
usable editor attached. It is not yet a competitive **general-purpose video
editor**.

```text
Recap pipeline:          8/10  (clear differentiation)
General NLE depth:       4/10  (below CapCut/Filmora)
Timeline UX:             4/10  (functional, visually weak)
Preview/transport UX:    4/10  (minimal)
Export UX:               3/10  (too few controls)
Media management:        4/10  (flat, metadata-poor)
Visual design:           5/10  (coherent but prototype-like)
Discoverability:         4/10  (features hidden or undocumented in UI)
Performance:             7/10  (good for 1080p; 4K is slow)
Release readiness:       6/10  (self-signed, no clean-VM proof)
```

The product should compete on **recap workflow**, not on "better than Resolve".

## Comparison

### General editors

| Area | DaVinci Resolve | Premiere Pro | Final Cut Pro | CapCut | Filmora | Assemble Core |
|---|---|---|---|---|---|---|
| Timeline depth | Excellent | Excellent | Excellent | Good | Good | Basic |
| Media bins/metadata | Excellent | Excellent | Good | Basic | Good | Basic |
| Source/record editing | Yes | Yes | Yes | Partial | Partial | Documented, not visible |
| Effects/templates | Excellent | Excellent | Good | Excellent | Excellent | Minimal |
| Color | Excellent | Excellent | Good | Basic | Basic | Basic |
| Audio mixer | Excellent | Excellent | Good | Basic | Good | Basic |
| Captions | Good | Good | Good | Excellent | Good | Basic |
| Collaboration | Yes | Yes | Yes | Yes | Partial | No |
| Ecosystem/plugins | Excellent | Excellent | Good | Limited | Limited | No |
| Learning curve | Steep | Steep | Medium | Low | Low | Medium |

### AI recap/repurposing tools

| Area | Descript | OpusClip | Kapwing | Canva | Veed | Assemble Core |
|---|---|---|---|---|---|---|
| Text-based editing | Excellent | No | Partial | Partial | Partial | Script table, not timeline-linked |
| Auto clipping | Good | Excellent | Good | Limited | Good | Shorts tool exists, not visible |
| Templates/branding | Good | Good | Excellent | Excellent | Excellent | Minimal |
| Captions | Excellent | Good | Good | Good | Excellent | Basic |
| Browser collaboration | Yes | Yes | Yes | Yes | Yes | No |
| Anime/comic recap | No | No | No | No | No | Strong |
| Script-to-voice pipeline | Good | No | No | No | Partial | Strong |
| Long-form export | Good | Limited | Good | Good | Good | Strong, tested |

## Where the product is genuinely strong

```text
Anime/comic ingest with panel detection
Script -> voice -> assemble -> export pipeline
Long-form 60-minute 1080p export
30-minute 4K export, tested
Narration timing and word budgets
Caption generation and ASS export
Audio ducking, loudness normalization
Recovery/resume and render manifests
Self-contained signed development build
```

This is a real niche workflow that generic editors do not provide.

## Concrete UI flaws

### 1. Timeline is visually underpowered

Observed in `phase-8/timeline_real_segments.png` and
`phase-9/timeline_polished_preview.png`:

- Clips are flat colored rectangles with no thumbnails or waveforms.
- No trim handles, transition badges, or effect indicators are visible.
- No audio meters or waveform peak display.
- Playhead is a thin line with no draggable head or time ruler ticks.
- Only four fixed semantic tracks; no add-track control.
- Timeline height is small relative to the empty preview.
- No visible snapping guides, ripple markers, or selection outlines.

This is the single largest reason the editor reads as a prototype.

### 2. Preview/transport is minimal

Observed in `timeline_polished_preview.png`:

- Large blank preview area with only centered "Timeline Preview".
- Transport is Play plus timecode; no scrub bar, frame step, loop, fullscreen,
  quality selector, or safe-area toggle.
- No audio level meter, frame rate badge, or resolution badge.
- Scopes/color features exist in docs but are not visible in this layout.

### 3. Export dialog is too thin

`export_dialog.png` contains only:

```text
Output path
Resolution
Frame rate
Quality
Format label
Export / Cancel
```

Missing:

```text
Codec and bitrate controls
Audio codec, sample rate, channels
Export range or selected clips
Hardware encoder selection
Captions burn-in/off
Color space and HDR handling
Estimated file size and duration
Render queue/background export
Preset management and destination presets
```

For a professional workflow, this dialog is the weakest screen.

### 4. Script Studio is cramped and truncates

`script_studio_dark.png` shows:

- 11 px table text and narrow columns.
- Bottom action row cut off: "Double-click narration to edit - drag rows to sel..."
- Story brief panel is a large empty box with placeholder text.
- "0 checks" next to "All checks passed" is contradictory.
- Vendor name "Claude 3.5 Sonnet vision (Anthropic)" is exposed as a setup
  dependency rather than an optional engine.
- No full-width editing mode, no segment cards, no batch narration tools.

### 5. Media and Asset Board are sparse

`asset_board_dark.png` shows:

- Three tiny cards in a large empty canvas.
- Metadata limited to dimensions and duration.
- No tags, ratings, usage counts, codec, frame rate, or audio channels.
- No list view density or column controls.
- "Project media / All media / samples / audio / comic_pages" is a shallow
  grouping, not a real bin/metadata system.

### 6. Home screen is clean but not productized

`home_final_dark.png`:

- One recent project card with a gradient placeholder, no thumbnail.
- No template gallery, tutorial project, or sample project.
- "1 setup item needs attention (API key)" appears before the user can edit.
- No duration, resolution, last-export status, or storage indicator on recents.
- Version shown as v1.0.0 while the product is 1.1.0.

### 7. Navigation and state inconsistencies

- An empty child item appears under "Assemble" in the timeline screenshot.
- Left nav mixes stages, tools, and settings with different visual weights.
- Version text differs between home (`v1.0.0`) and status bar
  (`Anime AI Studio v1.1.0`).
- Some screenshots show "Video Track"/"Narration Audio"; others mention
  V1/O1/A1/C1 conventions. The UI vocabulary is inconsistent.
- Footer reports "0 segments" even when the Script Studio shows 2 segments.

### 8. Typography, contrast, and density

- Many labels are 10-11 px and low-contrast gray.
- Large unused areas coexist with cramped tables.
- Purple and cyan accents are used inconsistently between screens.
- No visible focus outlines, hover states, or disabled-state styling in stills.
- No documented 125%/150%/200% UI scaling behavior.

### 9. Feature discoverability is poor

The docs claim many advanced features:

```text
Source monitor
Nested sequences
Multicam viewer
Curves
Scopes
Bins
Preset manager
Batch export
```

The default UI does not expose most of them. A user cannot discover these
features from the main editor without documentation. This is a product gap even
where the feature exists.

### 10. Performance is acceptable but not competitive

Verified:

```text
60-minute 1080p corpus:   ~10 minutes
30-minute 4K:             ~25 minutes, 4.56 GB output
4K normalization:         one worker for stability
Disk requirement:         roughly 17 GB free for 30-minute 4K
```

CapCut/Filmora users expect faster 4K exports and hardware encoding. The
current 4K path is reliable but slow and disk-hungry.

## What competitors do better

### CapCut

```text
Immediate template-driven editing
Auto captions and effects
Fast social export presets
Consumer-grade timeline polish
Cloud/mobile continuity
```

### DaVinci Resolve

```text
Professional color, audio, and editing
Node-based color and Fusion
Collaboration and render queue
Hardware-accelerated delivery
```

### Descript

```text
Text-first editing where deleting words cuts video
Studio Sound and filler-word removal
Collaboration and publishing
```

### OpusClip

```text
Automatic highlight detection and vertical reframing
Batch short generation
Virality scoring and captions
```

### Kapwing/Canva/Veed

```text
Browser collaboration
Templates and brand kits
Fast review/comment/share loop
```

## Where Assemble Core can win

Do not chase generic NLE parity. Win on:

```text
Anime episode -> recap in one pipeline
Comic/webtoon chapters -> vertical or long-form recap
Narration timing that fits the source
Character/story continuity across episodes
Panel-aware motion and captions
Fast repeatable series production
```

The defensible feature is the **pipeline**, not the timeline.

## Priority fixes

### P0 — Make the editor feel credible

1. Timeline visual upgrade:
   - Clip thumbnails and audio waveforms.
   - Trim handles and transition/effect badges.
   - Track headers with mute/solo/lock.
   - Proper ruler, draggable playhead, snap guides.
   - Audio meters.
2. Export dialog upgrade:
   - Presets, codec, bitrate, audio, range, captions, size estimate, queue.
3. Preview transport:
   - Scrub bar, frame step, loop, fullscreen, quality, safe areas.
4. Media panel:
   - Thumbnail/list views, metadata columns, tags, search, bins.
5. Script Studio:
   - Full-width table, 13 px text, no truncation, inline narration editor.
6. Fix version/nav inconsistencies:
   - One version source; remove empty nav item; consistent track names.

### P1 — Productization

```text
Template gallery and sample project
First-run setup that does not require an API key
Visible feature discovery for source monitor, multicam, scopes, bins
Keyboard shortcut overlay
Accessibility pass: contrast, scaling, focus states
Export queue with progress and cancel
```

### P2 — Competitive depth

```text
Effects/transition browser with previews
Title and caption style presets
Audio mixer with meters and buses
Color management and LUT workflow
Proxy status and hardware encoder selection
Collaboration/review links
Cloud or shared project storage
```

## Honest answer to "is our video editor good?"

```text
As a general video editor:        No. It is below CapCut/Filmora and far below
                                  Resolve/Premiere.
As an anime/comic recap tool:     Yes, promising and differentiated.
As a paid public product:         Not yet. The UI, export workflow, signing,
                                  and clean-VM QA are not ready.
As an internal production tool:   Yes, if the team works within its pipeline.
```

The fastest path to a better product is not more backend features. It is
**timeline readability, export control, and preview feedback**.
