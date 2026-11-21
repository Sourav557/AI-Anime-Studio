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

## Shared EditSession

`core/editor/session.py` now owns the project/timeline write:

```text
EditSession(project, timeline, path).sync_to_project()
  writes sequences
  writes active sequence
  writes markers
  writes compatibility segments
  clears timeline_outdated
```

`TimelineEditorView.sync_to_project()` uses this class. Pipeline stages use
`ensure_timeline()` to write the same canonical sequence.

## Agent dock

The Recap Copilot is no longer a modal dialog. `open_agent()` creates one
`QDockWidget` in the Studio window and reuses it:

```text
Right dock
  chat
  plan
  preview
  Apply / Undo
  series memory
```

Closing the dock keeps the conversation; reopening shows the same panel.

## Pipeline runner

Pipeline business logic now lives outside the UI:

```text
core/pipeline/runner.py
  run_task(project, task_type, extra_arg, project_path, progress)
      long / ingest / transcribe / analyze / outline / script
      bible / facts / critic / rewrite / voice / render_only
      shorts / thumbnails / seo

core/pipeline/render.py
  editor_timeline(project)
  render_project_video(project, output)
```

`main.WorkerThread` is now only a Qt wrapper:

```text
run_task(...) -> finished(message) or error(exception)
```

The canonical render helper is also shared with tests instead of living in
`main.py`.

## Editor input

`TimelineEditorView.refresh_from_project()` now reloads from:

```text
project.settings.sequences[active].timeline
```

`Project.segments` is only a fallback for legacy projects without a sequence.
Switching to the Edit stage no longer rebuilds the editor from segments.

Unsaved editor edits are preserved: the refresh is skipped while the editor is
dirty.

## Remaining unification work

This pass unifies persistence, the render path, the Studio header, the agent
dock, the pipeline-to-timeline write, pipeline orchestration and the editor
input path. It does not yet:

```text
replace Project.segments inside the analysis/script/voice stages
make every pipeline page a pure timeline editor view
```

`Project.segments` remains the analysis/script/voice model and the legacy CLI
compatibility view. The editor, render, save and orchestration paths are
canonical.
