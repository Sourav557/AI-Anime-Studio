# Asset Pack Platform

Build: `AssembleCore171`

## Current packs

```text
studio.titles.essential       6 titles
studio.transitions.essential  6 transitions
studio.overlays.essential     4 PNG overlays
studio.luts.essential         6 .cube LUTs
```

Total: **22 assets**, no cloud requirement.

## Use

```text
Assemble -> timeline overflow (...) -> Asset Library
```

Then:

```text
search / filter by type
select an asset
edit title text, duration or opacity
OK applies it at the playhead
Ctrl+Z undoes it
Import pack... installs a ZIP
```

## Pack layout

```text
assets/packs/<pack_id>/
  manifest.json
  templates/
  assets/
  thumbnails/
  previews/
  licenses/
```

Example manifest:

```json
{
  "schema_version": 1,
  "id": "studio.titles.essential",
  "name": "Essential Titles",
  "version": "1.0.0",
  "license": "CC-BY-4.0",
  "items": [
    {
      "id": "title.essential.slam",
      "type": "title",
      "name": "Slam Title",
      "category": "Titles / Essential",
      "duration": 3.0,
      "entry": "templates/slam.json",
      "render": {
        "text": "TITLE",
        "color": "#FFFFFF",
        "font_size": 84,
        "position": "center"
      }
    }
  ]
}
```

## Architecture

```text
core/assets/schema.py       manifest validation, safe paths
core/assets/registry.py     scan packs, search, resolve asset ids
core/assets/installer.py    safe ZIP install / uninstall
core/assets/application.py  title/transition/overlay/LUT/effect/audio apply
ui/components/asset_browser.py
  dark browser, type filter, search, parameters, ZIP import
```

`TimelineClip` now stores:

```text
asset_id
asset_params
```

The renderer already supports:

```text
ASS title style
track-1 overlays with alpha, opacity, blend modes, keyframes
xfade transitions
lut3d through effects["lut_path"]
```

## Verified

```text
asset platform tests: 4 passed
professional tests: 5 passed
asset library tests: 3 passed
Auto Edit tests: 5 passed
agent regression: 121 passed
v171 smoke: PASS
3s title + overlay + LUT render: pass
```

The rendered frame showed the title over the panel with the overlay/LUT applied.

## Not done yet

```text
thumbnail/preview generation
pack uninstall/update UI
signed packs / checksums
animated title templates
alpha video overlays
effect shader packs
project templates
marketplace
asset parameter inspector beyond text/duration/opacity
```

This is a working local-first asset platform, not the full Filmora/CapCut
marketplace scale.
