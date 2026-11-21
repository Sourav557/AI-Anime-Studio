# Unified UI Screenshots

These screenshots come from the actual PySide6 app running with the built-in
`Sample Recap` project. The same two assets and two clips appear across the
pipeline, editor, agent and export screens.

| Screenshot | Screen | What it proves |
|---|---|---|
| `00_connected.png` | Architecture | Pipeline, project, editor, agent and export share one sequence |
| `01_home.png` | Launcher | Video, comic and shorts entry points |
| `02_media_import.png` | Media & Import | Two imported assets in the active project |
| `03_script_studio.png` | Script Studio | Two segments, word budgets, script checks |
| `04_editor.png` | Timeline editor | Two clips, video/overlay/audio/caption tracks |
| `05_agent.png` | Recap Copilot | Agent docked beside the same timeline |
| `06_seo_export.png` | SEO & Export | Publish metadata and final render entry point |
| `07_shorts.png` | Shorts | Vertical highlight generation |
| `08_thumbnails.png` | Thumbnails | Cover generation |
| `09_settings.png` | Settings | Output, captions, framing, Director Pass |
| `10_diagnostics.png` | Diagnostics | FFmpeg, encoder, disk and provider checks |

## Connection status

```text
Pipeline → Project.segments            CONNECTED
Project.segments → canonical timeline  CONNECTED through project_sync
Editor ↔ canonical timeline            CONNECTED through EditSession
Agent ↔ canonical timeline             CONNECTED through typed patches
Export → canonical timeline            CONNECTED through render_project_video
Shorts / thumbnails / SEO → project    CONNECTED
```

The timeline editor does not read `Project.segments` directly. It reads and
writes:

```text
project.settings["sequences"][active]["timeline"]
```

`Project.segments` remains the analysis, script and voice representation, and is
mirrored for compatibility.

## Known gap

The standalone CLI comic path:

```text
python cli.py run-comic ...
```

still uses its own legacy renderer (`render_comic_video`) instead of the
canonical editor timeline. It now matches page orientation and trims white
margins, but it is not yet unified with the desktop editor renderer.
