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
General NLE depth:       5/10  (below CapCut/Filmora)
Timeline UX:             6/10  (rich canvas, cramped layout)
Preview/transport UX:    5/10  (functional, minimal feedback)
Export UX:               5/10  (presets/encoder, missing delivery controls)
Media management:        4/10  (bins exist, metadata poor)
Visual design:           6/10  (coherent, dense in the editor)
Discoverability:         5/10  (many features, weak hierarchy)
Performance:             7/10  (good for 1080p; 4K is slow)
Release readiness:       6/10  (self-signed, no clean-VM proof)
```

The product should compete on **recap workflow**, not on "better than Resolve".

## Comparison

### General editors

| Area | DaVinci Resolve | Premiere Pro | Final Cut Pro | CapCut | Filmora | Assemble Core |
|---|---|---|---|---|---|---|
| Timeline depth | Excellent | Excellent | Excellent | Good | Good | Good, 4 fixed tracks |
| Media bins/metadata | Excellent | Excellent | Good | Basic | Good | Bins, weak metadata |
| Source/record editing | Yes | Yes | Yes | Partial | Partial | Source dialog, no dual monitor |
| Effects/templates | Excellent | Excellent | Good | Excellent | Excellent | Basic dialogs |
| Color | Excellent | Excellent | Good | Basic | Basic | Wheels/scopes/LUTs, no management |
| Audio mixer | Excellent | Excellent | Good | Basic | Good | Ducking/loudness, no buses |
| Captions | Good | Good | Good | Excellent | Good | Caption track + ASS |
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

### 1. Timeline is rich but cramped

The live canvas paints video thumbnails, audio waveforms, trim handles,
keyframe dots, transition handles, markers, a snap guide, and a playhead. That
is real NLE behavior, not a flat mockup.

Remaining problems:

- Extra overlay tracks can be added; video/audio/caption tracks remain fixed.
- Tracks are short by default, so the timeline is squeezed under a tall monitor.
- Dense toolbar of same-weight buttons: Add Clip, Add Audio, Add Caption,
  Split, Delete, Ripple Delete, Tools, Snap, Fit, Zoom.
- A master audio peak meter now sits in the transport.
- Track-height resize now exists (V+/V-); tracks can be 34-120 px.
- Repeating filmstrip thumbnails now exist.
- The empty timeline hides the canvas strength until media is added.

The gap is layout and hierarchy, not missing timeline primitives.

### 2. Preview/transport is functional but under-instrumented

The monitor exposes Scopes, Safe Areas, Composite Preview, 9:16 and Fit.
Transport exposes previous, play, next, start, end, stop, and audition.

Missing:

- Scrub bar or click-to-seek on the monitor.
- Audio level meters.
- Quality/proxy selector and resolution/fps badge.
- Frame step, scrub bar, loop and fullscreen now exist.
- Visible scopes or safe-area state when toggled.

### 3. Export dialog has presets but weak delivery controls

Current dialog does include:

```text
Output path
Preset save/delete/import/export
Resolution
Frame rate
Quality
Encoder: CPU, NVENC, Quick Sync, AMF
Dynamic loudness normalization
```

CRF, video bitrate and audio bitrate are now exposed. Still missing:

```text
Export range or selected clips
Captions burn-in/off
Color space and HDR handling
Destination presets
```

An estimated file size is now shown.

It is mid-level, not professional delivery.

### 4. Script Studio is cramped and truncates

`script_studio_dark.png` shows:

- Table text is now 12 px with 68 px rows.
- The hint moved below the action row and wraps.
- Story brief panel is a large empty box with placeholder text.
- The checks metric now reads "All checks clear" when nothing is wrong.
- Vendor name "Claude 3.5 Sonnet vision (Anthropic)" is exposed as a setup
  dependency rather than an optional engine.
- No full-width editing mode, no segment cards, no batch narration tools.

### 5. Media Library is sparse at the edges

The live editor has real bins (All Bins, Unassigned, New Bin), search, media
type filters, import, source, effects and transitions.

Remaining problems:

- Metadata is limited to dimensions and duration.
- No tags, ratings, usage counts, codec, frame rate, or audio channels.
- No column/list density with sortable metadata.
- Effects and Transitions are small dropdown buttons, not browsable libraries
  with previews.
- Empty state uses a large blank area.

### 6. Home screen is clean but not productized

`home_final_dark.png`:

- One recent project card with a gradient placeholder, no thumbnail.
- A template row now starts anime, comic or short projects.
- An API key is no longer treated as a blocking first-run issue.
- No duration, resolution, last-export status, or storage indicator on recents.
- Version shown as v1.0.0 while the product is 1.1.0.

### 7. Header and state inconsistencies

- Home version is now `v1.1.0`, matching the main status bar.
- The editor header now shows project name and save state; export status is
  still carried by the Export button.
- Workspace tabs (Edit/Color/Audio/Delivery) are shallow; they do not rearrange
  panels or expose page-specific tools.
- The top menu is only File/Help; project/generate/export actions are elsewhere.
- Focus, Undo, Redo, Apply and Export are text buttons of similar visual weight.

### 8. Typography, contrast, and density

- Many labels are 10-11 px.
- Low-contrast gray secondary text on dark panels.
- Dense toolbar buttons compete with clip content.
- Large unused areas coexist with cramped tables.
- No documented 125%/150%/200% UI scaling behavior.
- Focus rings and disabled states are not consistently styled.

### 9. Feature discoverability is uneven

The live UI now exposes Scopes, Safe Areas, Composite Preview, Effects,
Transitions, bins, keyframe curves, markers, and export presets.

Still hard to discover:

- Source monitor and insert/overwrite workflow.
- Nested sequences and multicam.
- Batch export queue.
- Preset manager/library.
- Track targeting and patching.
- Keyboard shortcut reference beyond the status bar.

Docs and screenshots lag behind the code, which makes the product look less
capable than it is.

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

Implemented in the 1.1.0 polish pass:

```text
Single home version string (v1.1.0)
CRF control in the export dialog
Video/audio bitrate controls
Export size estimate
Fullscreen program monitor
Taller timeline tracks (56 px)
Repeating filmstrip thumbnails
Vertical track zoom (V+/V-)
Preview scrub bar and loop playback
Project name and save-state badges in the editor header
Larger Script Studio type and row height
Script Studio hint no longer clipped
Consistent "All checks clear" metric
Master audio peak meter in the transport
Audio codec, sample-rate and channel controls
Stronger muted-text contrast and larger hints
Visible keyboard focus rings
High-DPI passthrough scaling
Accessible names on key editor controls
Caption style presets: Clean white, Bold yellow, Minimal top, High contrast
Proxy quality selector: 360p / 540p / 720p
Export queue dialog with reorder, remove and clear
Extra overlay tracks with track-4+ rendering
Output color space and range tagging
Audio bus mute/solo and renderer enforcement
Title cards with per-title ASS styling and presets
HDR10 10-bit HEVC export with BT.2020/PQ tags
Local review package: HTML summary, project/timeline JSON, ZIP
Dead duplicate home views removed
```

Remaining:

### P0 — Make the editor feel credible

1. Timeline layout upgrade:
   - Taller tracks, add-track control, vertical zoom.
   - Audio meters and peak readout.
   - Repeating filmstrip thumbnails and better clip labels.
   - Reduce toolbar competition with clip content.
2. Export delivery upgrade:
   - Bitrate/CRF, audio codec, range, captions, size estimate, queue.
   - Keep existing presets and encoder choice.
3. Preview transport:
   - Scrub bar, frame step, loop, fullscreen, audio meters.
   - Keep existing scopes/safe-area/composite controls.
4. Media panel:
   - Metadata columns, tags, sortable list view.
   - Browsable effects/transition library with previews.
5. Script Studio:
   - Full-width table, 13 px text, no truncation, inline narration editor.
6. Fix header/version inconsistencies:
   - One version source.
   - Project name, save state, export status in the editor header.

### P1 — Productization

```text
Visible feature discovery for source monitor, multicam, scopes, bins


```

### P2 — Competitive depth

```text
Cloud collaboration and shared project storage (server)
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
