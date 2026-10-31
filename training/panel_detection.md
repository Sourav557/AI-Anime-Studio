# Comic Panel Detection Training

This pipeline trains a one-class YOLOX detector for comic panels and loads its
ONNX export in the desktop app. It does not include trained weights.

## Data

Recommended starting set:

- **Manga109-s / MangaSeg** for manga panels and masks
- **comix_books_v0** for diverse Western comic page layouts
- **eBDtheque** as a small reading-order test set

Use only data whose licence covers commercial training and derivative model
weights. Keep the test volumes out of training.

Start with 2,000–5,000 pages. A full 100k-page dump is not needed for the first
model and will not fit comfortably in 100GB.

## Convert annotations

### Manga109 native XML

Manga109 ships XML frame annotations. Convert them directly:

```powershell
venv\Scripts\python.exe tools\prepare_manga109.py `
  --root E:\datasets\Manga109 `
  --output E:\datasets\manga109_coco.json
```

Then convert to the YOLOX COCO layout. Note `--images` points to the
Manga109 `images` subfolder, because annotation file names include the book:

```powershell
venv\Scripts\python.exe tools\prepare_panel_dataset.py `
  --images E:\datasets\Manga109\images `
  --coco E:\datasets\manga109_coco.json `
  --output E:\datasets\panel_coco `
  --categories panel `
  --group-regex "^([^/]+)/" `
  --val-ratio 0.15 `
  --test-ratio 0.15 `
  --format coco
```

The grouping regex keeps every volume in one split.

### comix-v0.1 public shards

`comix-v0_1-pages-tiny` is public CC0 and already has YOLOX-compatible splits:

```powershell
venv\Scripts\python.exe tools\prepare_comix.py `
  --tars E:\datasets\comix_tiny `
  --output E:\datasets\comix_coco `
  --source fasterrcnn
```

This writes `train2017/`, `val2017/`, `test2017/`, and matching
`annotations/instances_*.json`. The panel boxes are model-generated, not human
gold; use the test split to measure the real result before trusting it.

### COCO input

The generic converter accepts COCO JSON with `bbox` or polygon `segmentation`
fields. Use `--format coco` for YOLOX training; use `yolo` only for inspection.

```powershell
venv\Scripts\python.exe tools\prepare_panel_dataset.py `
  --images E:\datasets\manga109\pages `
  --coco E:\datasets\manga109\panels_coco.json `
  --output E:\datasets\panel_coco `
  --categories panel `
  --group-regex "^(.*?)_page" `
  --val-ratio 0.15 `
  --test-ratio 0.15 `
  --format coco
```

Group by volume/book so pages from a test book never appear in training.

YOLOX output:

```
panel_coco/
  train2017/
  val2017/
  test2017/
  annotations/instances_train2017.json
  annotations/instances_val2017.json
  annotations/instances_test2017.json
```

The `yolo` format writes `images/`, `labels/`, and `dataset.yaml` for
inspection or another trainer.

Inspect the labels before training. Mask-only datasets must be converted to
boxes; SAM2 or a segmentation model is required for true masks.

See [kaggle_setup.md](kaggle_setup.md) for the GPU notebook steps, or import
[panel_yolox_kaggle.ipynb](panel_yolox_kaggle.ipynb) directly into Kaggle.

## Train YOLOX on Kaggle/cloud

YOLOX is Apache-2.0. Do not substitute Ultralytics YOLO without a commercial
licence.

1. Clone YOLOX and install its requirements in the GPU notebook.
2. Upload the `panel_yolo` dataset.
3. Create a custom experiment with:
   - `num_classes = 1`
   - `depth = 0.33`, `width = 0.375` for YOLOX-Tiny
   - input size 640
   - dataset paths from `dataset.yaml`
4. Start from the public YOLOX-Tiny checkpoint; do not train from scratch.
5. Train with mixed precision and a batch size that fits the GPU.
6. Evaluate on the held-out split using IoU and panel F1.
7. Export ONNX with `decode_in_inference=True`.

Typical training command shape:

```bash
python tools/train.py -f exps/example/custom/yolox_tiny_panel.py \
  -d 1 -b 8 --fp16 -o -c weights/yolox_tiny.pth
```

Exact paths depend on the YOLOX checkout and dataset layout.

## Load in the app

Settings → **Comic panel detection**:

- Backend: **YOLOX ONNX (learned)**
- Model path: `models/panel_yolox_tiny.onnx`

Or in `project.json`:

```json
{
  "panel_backend": "yolox",
  "panel_model_path": "models/panel_yolox_tiny.onnx",
  "panel_input_size": 640,
  "panel_score_threshold": 0.3,
  "panel_nms_threshold": 0.45,
  "panel_tile_height": 1280,
  "panel_tile_overlap": 160,
  "panel_tile_aspect_ratio": 3.0,
  "panel_webtoon_splitter": true,
  "panel_webtoon_aspect_ratio": 3.0,
  "panel_page_splitter": true,
  "panel_drop_text_boxes": true,
  "panel_associate_text": true,
  "panel_reading_order": "auto"
}
```

Tall strips with `height / width > 3` use the **webtoon strip splitter**:
row/column whitespace segmentation, with YOLOX fallback only when the splitter
finds fewer than two panels.

Page-shaped comics use the **page splitter** (row/column whitespace and contour
candidates), fused with YOLOX boxes. Contained small boxes are treated as
bubbles/text and removed.

`clean_panel_boxes` removes thin strip artifacts, near-blank white/black crops,
and boxes with no edge content, then clamps boxes to the page. Nearby text boxes
are attached to the nearest panel; unattached text-only boxes are dropped.
Panels are ordered top-to-bottom and then left-to-right. Set
`panel_reading_order` to `rtl`, `manga`, or `right-to-left` for right-to-left
page layouts.

This is a deterministic improvement, not a substitute for human-corrected
webtoon labels or a segmentation model.

OpenCV remains the fallback when no model is configured.

## Trained model from comix-v0.1

A YOLOX-Tiny model was trained on the public comix-v0.1 pages:

- train: 3,132 pages / 19,456 boxes
- validation: 82 pages / 491 boxes
- test: 138 pages / 910 boxes
- 100 epochs on a Kaggle T4
- validation AP: 93.32
- held-out test: panel F1 0.9419, precision 0.9525, recall 0.9393
- CPU inference: about 77ms/page
- ONNX size: 19.3MB

These metrics are measured against the dataset's **model-generated** panel boxes,
not human ground truth. Treat them as a baseline, not production accuracy.

The model is loaded through:

```json
{
  "panel_backend": "yolox",
  "panel_model_path": "models/panel_yolox_tiny.onnx",
  "panel_score_threshold": 0.3
}
```

## Evaluate

Use the same held-out comics for every candidate model. Report:

- panel precision, recall, F1 at IoU 0.5
- page-level detection coverage
- reading-order accuracy
- inference time per page

Do not promote a model based on training loss alone.
