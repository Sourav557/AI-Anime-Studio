# Panel segmentation data pipeline

## Why segmentation

Panel detection as bounding boxes confuses gutters, speech balloons, and full-page
art. The production target is an instance/semantic segmentation model:

- panel mask
- balloon mask
- text mask
- background

Boxes are derived from masks for the existing UI.

## Licensed data sources

| Source | License / access | Use |
|---|---|---|
| [CoMix / Comic Books Dataset v0](https://huggingface.co/datasets/emanuelevivoli/comix_books_v0) | CC0-1.0 on the dataset card | public-domain layout pretraining, panel masks |
| [DCM772](https://gitlab.univ-lr.fr/crigau02/dcm-dataset) | public-domain comics; annotations by authors | evaluation, panel boxes |
| [ComicScene154](https://github.com/Knorrsche/ComicScene154) | public-domain comics; check repo terms | small benchmark |
| [MangaSegmentation](https://huggingface.co/datasets/MS92/MangaSegmentation) | gated; check license | manga masks, only with permission |
| [Manga109](https://manga109.org/) | gated; commercial permission required | manga evaluation/fine-tune |
| `manga-2022-digital` archive item | no license or rights metadata; commercial manga scans | **do not use** |
| Pepper&Carrot | CC BY 4.0 but AI derivation prohibited | **do not use for AI** |

A paid reading subscription is not a training license. Keep the written permission
for every commercial dataset in `training/rights/`.

## Pipeline

### 1. Synthetic tall strips

```powershell
venv\Scripts\python.exe tools\build_synthetic_webtoons.py `
  --panels "samples\panels" `
  --output "samples\synthetic_webtoons" `
  --count 20 `
  --width 800
```

Outputs:

```text
samples/synthetic_webtoons/
  images/          rendered tall strips
  masks/           binary panel masks
  annotations.json COCO boxes and polygons
  dataset.json     manifest
```

The generator composes public-domain panel images into vertical strips with white
gutters. Masks are exact by construction, so this produces unlimited labelled
layout data without copyright risk.

### 2. External image/mask data

CoMix, DCM, or SAM-corrected masks can be validated and split by series:

```powershell
venv\Scripts\python.exe tools\prepare_mask_dataset.py `
  --images path\to\images `
  --masks path\to\masks `
  --output path\to\dataset `
  --group-regex "^(.*?)_\d+$"
```

Outputs `manifest.json`, `train.txt`, `val.txt`, `test.txt`. Splits are grouped by
series, not random pages, to avoid art-style leakage.

### 3. Normalize masks for SegFormer

```powershell
venv\Scripts\python.exe tools\normalize_segmentation_dataset.py `
  --images path\to\images `
  --masks path\to\masks `
  --output path\to\semantic_dataset `
  --class-map "0:0,255:1" `
  --classes "background,panel" `
  --license "CC0 / public domain"
```

Outputs `images/`, `masks/`, and `dataset.json`.

### 4. Kaggle training

Open:

```text
training/panel_segformer_kaggle.ipynb
```

Upload the normalized dataset as a Kaggle dataset and update `DATA_ROOT` in the
first code cell. The notebook trains SegFormer-B2, evaluates mIoU/Dice, saves the
best checkpoint, and exports `panel_segformer.onnx`.

It is not executed in this repository. Run it on Kaggle with a GPU.

### 5. Mask utilities

`core/perception/segmentation.py` provides:

- `clean_mask` — close gaps and remove tiny components
- `mask_to_boxes` — connected components to top-to-bottom boxes
- `boxes_to_mask` — known boxes to training mask
- `mask_polygon` — contour to COCO polygon

## Model target

Start with a SegFormer-B2/B3 or U-Net segmentation model. Do not start with
Ultralytics YOLO weights; the AGPL license is a commercial risk.

Training inputs:

```text
image:  RGB 1024–1280 px
mask:   uint8, 0 = background, 1 = panel, 2 = balloon, 3 = text
```

For tall webtoons:

1. tile to 1024–1280 px with overlap
2. predict masks
3. stitch masks
4. connected components
5. mask-to-box
6. order panels

## Accuracy gate

Do not ship until a held-out series benchmark reaches:

```text
panel mask IoU        > 0.90
boundary F1           > 0.90
box AP@0.5            > 0.95
pages needing edits   < 5%
manual edits per page < 0.2
```

## Local baseline result

A small U-Net was trained locally on:

- comix-v0.1 public-domain pages with model-generated panel boxes
- ComicScene154 public-domain pages with human panel boxes

Command:

```powershell
C:\ProgramData\anaconda3\python.exe -u training\train_unet_baseline.py `
  --comix "datasets\comix_masks" `
  --comicscene "datasets\comicscene_masks" `
  --output "models\panel_unet_baseline.pt" `
  --size 128 --epochs 2 --limit 120 --batch 8
```

Real measured result:

```text
best validation IoU: 0.8932
test IoU:            0.8888
```

The validation set mixes comix rectangle masks and ComicScene human boxes, so
this is **not** a webtoon accuracy score.

The exported model is:

```text
models/panel_unet_baseline.onnx
```

A direct run on three webtoon pages produced only 1–2 panels per page. That is
far below production quality. The model is a data-pipeline baseline, not a
replacement for the app detector.

## Current status

Implemented and tested:

- synthetic webtoon generator
- mask-to-box conversion
- semantic mask normalization
- external dataset discovery and series-grouped manifest
- SegFormer Kaggle training/export notebook (syntax-validated)

Not trained yet:

- SegFormer/U-Net weights
- webtoon mask dataset
- CoMix download (gated Hugging Face access)
- MangaSeg/Manga109 commercial permission
- Kaggle GPU execution

No model accuracy is claimed until the licensed data and training run exist.


## CoMix local run

Downloaded one CoMix shard (688 pages) and extracted 228 pages with SAMv2 panel masks.

Training:

```text
U-Net, 128x128
152 train / 38 val / 38 test CoMix pages
3 epochs, CPU
```

Result:

```text
best validation IoU: 0.8891
test IoU:            0.8854
```

Exported:

```text
models/panel_unet_comix_v2.onnx
```

Real webtoon test remained inconsistent (1-10 panels on Dragonslayer pages). This is
still a domain-gap baseline, not a production model.

The Kaggle private dataset upload and private GPU kernel were prepared, but the
kernel remained QUEUED. The local run above is the completed result.
