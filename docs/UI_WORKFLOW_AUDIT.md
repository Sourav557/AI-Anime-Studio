# UI and Workflow Audit

## Screenshots

Before:

![Before](screenshots/current_assemble_audit.png)

After workspace/timeline pass:

![After](screenshots/ui_v2_final2.png)

With media and clips:

![Clips](screenshots/ui_v2_clips_2.png)

## Verdict

The editor is functional and visually coherent, but before this pass it looked
like a well-styled prototype rather than a professional NLE. The main reasons:

- The Activity panel consumed a large empty column by default.
- No workspace modes; every panel was always visible.
- No focus/theater mode.
- Timeline lacked visible snap, fit and zoom-step controls.
- Transport had only Prev/Next, Play and Audition.
- Long empty timeline had no onboarding hint.
- Format labels used double hyphens and millisecond time.
- Track names read `Video T1` instead of standard `V1/O1/A1/C1`.
- Media and inspector panels had no meaningful hierarchy when empty.

## Implemented in this pass

```text
Workspace tabs: Edit / Color / Audio / Delivery
Ctrl+Alt+1..4 workspace shortcuts
Focus mode hides both panels and timeline
Snap toggle wired to canvas snapping
Fit-to-sequence zoom
Zoom -/+ buttons
Home/End shortcuts
Go-to-start / go-to-end / Stop transport
SMPTE-style HH:MM:SS:FF timecode
Aspect badge (9:16 / 16:9 / 1:1)
Standard V1/O1/A1/C1 track naming
Empty-timeline onboarding text
Activity panel hidden by default with a restore handle
Larger 48 px tracks
Refined panel borders and workspace tab styling
Source Monitor with scrub, Mark In/Out and Insert/Overwrite edits
Smart media bin filter: All / Video / Audio / Images / Unused
Inspector Mixer tab with Dialogue/Music/Effects faders and decoded peak meters
Multicam Viewer with live synchronized angle playback
Keyframe Curves with Position X/Y
Editable Captions list with seek/edit/delete
User-created media bins with assignment and filtering
Sequence tabs with independent timelines and context-menu rename/delete
Nested sequence clips with Open Nested Sequence tab switching
Sequence Settings with per-sequence format, quality and encoder presets
Hierarchical bins with rename, move, delete and child-bin creation
Drag media onto the hierarchical bin tree to assign it
Nested clips show live child frames, child audio preview, and merged child overlays/captions
Paused Program Monitor frames composite overlays and captions
Sequence-local export presets with a dedicated manager, JSON import/export and shared library merge
Undoable bin assignment and bin tree changes
Bin history browser with restore-to-point
Project Settings History browser, JSON import/export, secret filtering and settings-page capture
Shared preset library with conflict-safe merge, sync folder, background watcher and project-local fallback
Core editor starts safely without a project
```

Source Monitor:

![Source](screenshots/source_monitor.png)

Workflow v3 with mixer:

![Workflow](screenshots/ui_v3_workflow.png)

Sequences and nested clips:

![Sequences](screenshots/ui_v5_sequences.png)

## Comparison with professional editors

| Area | Premiere Pro | DaVinci Resolve | Final Cut Pro | CapCut | This editor |
|---|---|---|---|---|---|
| Workspace pages | Edit, Color, Audio, Graphics, Productions | Cut, Edit, Fusion, Color, Fairlight, Deliver | Edit, Color, Audio | Simple edit workspace | Edit/Color/Audio/Delivery tabs, shallow modes |
| Source monitor | Yes, dual monitor | Yes | Yes | Source preview | No source monitor |
| Timeline | Tracks, nested sequences, source patching | Tracks, edit page | Magnetic timeline, roles | Simple magnetic | Four semantic tracks, no nesting |
| Media management | Bins, metadata, proxies | Media pool, metadata, smart bins | Libraries, events | Cloud projects | Flat media bin, no bins/metadata |
| Inspector | Effect controls, keyframes | Inspector, nodes | Inspector | Basic controls | Edit/Motion/Effects/Info tabs |
| Keyframe editing | Graph editor | Curves, spline | Keyframe editor | Limited | Numeric fields and dialogs, no graph editor |
| Color | Lumetri, scopes, LUTs | Node graph, color management, LUTs | Color wheels, curves | Filters | Color wheels, RGB/luma scopes, LUT import |
| Audio | Track mixer, submixes, loudness | Fairlight buses, meters, loudness | Roles, loudness | Ducking | Bus gains, ducking, dynamic/two-pass normalization, no meters |
| Multicam | Source monitor multicam | Multicam editor | Multicam clip | Limited | Angle cuts and waveform sync, no multicam viewer |
| Motion tracking | Point tracker, mask tracker | Fusion tracker | Object tracking | Motion tracking | Template point tracker to overlay keyframes |
| Captions | Captions panel | Subtitle track | Captions | Auto captions | Caption track, ASS export, no caption panel |
| Export | Media Encoder queue | Render queue | Share destinations | Direct/cloud | Single + batch export, persistent queue |
| Collaboration | Productions, Team Projects | Cloud review | Shared library | Cloud | None |
| AI workflow | Limited | Some | Limited | Strong effects | Strong recap pipeline, script/voice/SEO stages |

## Workflow assessment

Current workflow:

```text
Media & Import -> Script -> Voice -> Assemble -> SEO & Export
```

This is a coherent **recap-production pipeline** and a genuine differentiator
against generic NLEs. It is not a general-purpose editing workflow yet:

- No project bin or scene organization inside the editor.
- No source monitor or source/record editing.
- No sequence management or nested sequences.
- No clip roles beyond the four fixed tracks.
- No effect parameter graph or keyframe editor.
- No audio mixer panel with live meters.
- No color page or node graph.
- No export queue UI with per-job details; batch is behind Tools.
- No workspace layout persistence.

## Priority roadmap

### P0 — Professional workflow block

```text
Clip roles and color labels
Cross-machine settings history
Real-time preset sync (5-second polling)
```

### P1 — Depth

```text
Nested sequences / compound clips
Multicam viewer with angle grid
Effect browser with search and preview
Transition drag handles
Track mixer with submix routing
Render queue panel
Proxy toggle and proxy status column
```

### P2 — Polish

```text
Customizable shortcuts
User layouts
Recent projects / autosave history browser
Project templates
Cloud review
```

## Honest position

This pass materially improves the shell and editing workflow, but it does not
make the editor a Premiere/Resolve-class application. The remaining gaps are
structural: source/record editing, bins, sequence management, keyframe graphs,
meters and workspace persistence. Those should be implemented as a dedicated
editing-workflow phase, not as more panel styling.
