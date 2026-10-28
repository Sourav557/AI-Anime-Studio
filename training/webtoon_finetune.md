# Webtoon Panel Fine-Tuning

## Candidate set

`E:\datasets\webtoon_candidates` contains:

- 180 sampled pages from all three series
- 1,042 model-generated panel boxes
- 7 pages with zero detected panels
- COCO file: `annotations/instances_all.json`
- review table: `candidates.csv`
- overlays: `overlays/`

The boxes are **candidates only**. They are not training labels until corrected.

## Correct the boxes

Use CVAT or Label Studio:

1. Upload `images/`.
2. Import `annotations/instances_all.json` as COCO annotations.
3. Fix:
   - delete full-width false boxes
   - add missing panels
   - split merged panels
   - remove boxes covering only empty whitespace
4. Export corrected COCO.

For vertical strips, draw one box per actual comic panel, not one box per
horizontal slice.

Recommended split by series:

- train: A Man's Man + +99 Reinforced Wooden Stick
- validation: A Dragonslayer's Peerless Regression
- optional test: hold out chapters from A Man's Man

Do not random-split pages from the same chapter.

## Fine-tune

Start from the existing checkpoint:

```
best_ckpt.pth
```

Use the YOLOX-Tiny experiment and reduce the learning rate. Suggested first run:

- 30–50 epochs
- batch 4–8
- input 640
- mosaic augmentation enabled
- early stopping / evaluate every 5 epochs

Do not start from random weights.

## Evaluate

Compare the fine-tuned model against the current model on **human-corrected**
webtoon panels:

- panel F1 at IoU 0.5
- pages with zero detections
- full-width false-positive rate
- inference time per page

Do not compare only on the candidate boxes; that would repeat the model's
mistakes.

## Pseudo-label experiment (failed)

A 30-epoch fine-tune from `best_ckpt.pth` was run using the uncorrected
candidate boxes:

- train: 143 pages / 294 boxes
- validation: 30 Dragonslayer pages / 748 boxes
- best validation AP: **17.97**

The exported `panel_yolox_webtoon.onnx` was worse in practice:

- A Man's Man page: 4 boxes vs 2 for the original, but lower confidence
- Dragonslayer strip: 94 boxes, heavily over-detected

This model is **not integrated** into the app. It is kept only as a failed
experiment. The original comix model remains active.

The failure confirms that pseudo-label self-training on bad webtoon boxes
reinforces the wrong layout. Human correction is required before fine-tuning.

## Current status

The comix-trained model detects normal comic pages reasonably but produces
full-width bands on many vertical webtoon strips. Tiling improves resolution but
does not solve the layout domain gap.
