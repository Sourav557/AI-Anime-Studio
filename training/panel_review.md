# Creating Panel Boxes

Use the built-in reviewer to correct candidate boxes.

## Launch

```powershell
cd "C:\Users\SOURAV RAJBANSHI\Desktop\Anime AI studio 1"

venv\Scripts\python.exe tools/review_panels.py `
  --coco "E:\datasets\webtoon_candidates\annotations\instances_all.json" `
  --images "E:\datasets\webtoon_candidates\images" `
  --output "E:\datasets\webtoon_corrected.json"
```

The tool starts at the first page and loads the candidate boxes.

## Controls

| Action | How |
|---|---|
| Draw a new panel | Click **Draw Box**, drag a rectangle around the panel |
| Stop drawing | Click **Draw Box** again |
| Select a box | Click it |
| Move a box | Drag it |
| Delete a box | Select it, press **Delete** |
| Previous page | **Left arrow** or **Previous** |
| Next page | **Right arrow** or **Next** |
| Save | **S** or **Save Corrections** |
| Zoom | Mouse wheel |

Draw one box per actual comic panel. Include the panel artwork and any speech
bubbles that belong inside that panel. Do not draw a box around blank white space.

## Workflow

1. Correct 20–30 pages first.
2. Save to `E:\datasets\webtoon_corrected.json`.
3. Inspect a few pages again.
4. If the workflow is manageable, correct 150–200 pages.
5. Send me the corrected JSON.

## Important

The preloaded boxes are candidates. Delete wrong boxes instead of accepting them.
If a box is slightly off, delete it and redraw it; the current tool does not have
resize handles.

Do not upload `instances_all.json` as corrected data. The corrected file is
`webtoon_corrected.json`.
