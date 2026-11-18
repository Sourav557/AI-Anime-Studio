# Unified Studio Data and Render Path

## What changed

Before this pass the app had two edit representations and two final render paths:

```text
pipeline pages -> Project.segments -> legacy renderer
editor page    -> Timeline          -> editor renderer
```

The editor timeline was stored only in its autosave sidecar. Apply wrote only the
base video track back to `Project.segments`, so overlays and captions could be
lost, and pipeline export ignored editor edits.

After this pass:

```text
Project
  settings.sequences[seq] = canonical Timeline JSON
  settings.active_sequence
  settings.timeline_outdated
  segments = flattened compatibility view

Any render:
  project timeline exists and is current -> core.editor.render.render_timeline
  otherwise                              -> legacy pipeline renderer
```

## Canonical state

`project.settings["sequences"]` stores each sequence:

```json
{
  "seq1": {
    "name": "Sequence 01",
    "timeline": {"clips": [], "markers": [], "muted_tracks": []},
    "settings": {"width": 1080, "height": 1920, "fps": 30}
  }
}
```

`settings["active_sequence"]` selects the sequence used for export.

`Project.segments` remains for:

```text
ingest / analysis / script / voice compatibility
legacy projects
CLI modules that do not know about the editor
```

## Save path

`TimelineEditorView.sync_to_project()`:

```text
stores the active sequence
stores all sequences in project.settings
flattens nested sequence clips for project.segments
stores markers
clears timeline_outdated
```

`MainWindow.save_project_file()` calls `sync_to_project()` before writing
`project.json`. The project JSON is still written atomically.

## Export path

`main._render_project_video()`:

```text
if project has a current editor timeline:
    render_timeline(...)
else:
    render_comic_video(...) or render_long_video(...)
```

So the pipeline "Export final video" button, the editor export, batch export and
agent preview use the same timeline and the same renderer whenever an editor
timeline exists.

## Invalidation

Pipeline stages that regenerate source/audio mark the timeline stale:

```text
ingest
transcribe
voice
long
comic
```

When `settings["timeline_outdated"]` is true, export falls back to the legacy
renderer rather than rendering an old timeline over new segments.

Re-importing source clears sequences and marks the timeline stale.

## Verification

```text
tests/test_editor_project_bridge.py
  project persists captions/overlay clips
  _editor_timeline loads the canonical sequence
  stale timeline is rejected
  pipeline render calls render_timeline for editor projects
  legacy project falls back
```

## Single Studio header

`TimelineEditorView` now accepts `embedded=True`. In the Studio the duplicate
editor header is hidden, and the global header carries:

```text
brand
project name
save state
Agent
Export
```

The timeline toolbar now keeps only the primary actions:

```text
sequence tabs · Track · Add Clip · Title · Split · Delete
Tools · Snap · Fit · Zoom · V- · V+ · Add Track (in Tools)
```

Low-frequency actions moved into **Tools**:

```text
Add Audio
Add Caption
Ripple Delete
Nest Sequence
Sequence Settings
Add Overlay Track
```

This removes the 1600px toolbar clipping.

## Remaining unification work

This pass unifies data persistence and the render path. It does not yet:

```text
replace Project.segments with Timeline as the pipeline's only working model
move pipeline orchestration out of main.py
merge the pipeline header and editor header into one shell
dock the agent panel across both modes
```

Those are the next structural steps. The render and save paths are now one.
