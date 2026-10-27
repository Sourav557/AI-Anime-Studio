# Dataset Registry for Anime AI Studio

The goal is not “collect anime images.” Each model needs a different label type.

## Comics and panels

| Dataset | Labels | Use for | License / caution |
|---|---|---|---|
| **comix_books_v0** (Hugging Face) | panels, characters, captions, SAM2 masks, train/val/test splits | YOLOX panel detector, SAM2 refinement, OCR, character detection | Dataset card says CC0-1.0; gated access. Verify provenance before commercial use. |
| **comix-v0_1-pages-tiny** (Hugging Face) | 3,521 public-domain pages, FasterRCNN panel boxes, SAM2 masks, official splits | immediate YOLOX pretraining and benchmark | Public CC0, no gate; detections are model-generated and known to be imperfect. |
| **Manga109 / Manga109-s** | frames, text, faces, bodies; 109 volumes | manga panel/character/OCR domain; Manga109-s has an industrial-use subset | Academic terms; industrial subset requires agreement. Do not assume commercial rights. |
| **eBDtheque** | panels, speech balloons, text lines, reading order (100 pages) | evaluation and reading-order logic | Research-oriented; small. |
| **ComicScene154** | public-domain comics with panel/scene boundaries | scene segmentation evaluation | Public-domain Golden Age comics; not modern manga. |
| **COMICS** (Golden Age) | 198k pages, mostly pseudo-labels | pretraining/weak supervision | Public-domain source; most annotations are automatic, not gold. |
| **Danbooru / Safebooru** | image tags, not panels/shots | character/style tagging, image generation | Copyright and site terms vary; not a panel/shot dataset. |

## Video

| Dataset | Labels | Use for | License / caution |
|---|---|---|---|
| **TransNetV2 public checkpoint** | shot boundaries learned from public data | pretrained shot detector | Verify the checkpoint/source license; still evaluate on anime. |
| **User-provided 20 videos** | manual shot cuts, optional character labels | anime-domain benchmark and fine-tune | Only with rights/permission. |
| **Public-domain clips** | manual cuts | smoke tests and weak benchmark | Rights are clear; domain may differ. |

Anime-Planet / MyAnimeList metadata is for recommendations/NLP, not visual shot detection. Scraping those sites violates their terms; do not use it.

## OCR and characters

- **Manga109 text/frames**: OCR evaluation and panel text association.
- **comix_books_v0 captions/masks**: character/panel linkage.
- **manga-ocr / PaddleOCR**: OCR runtime, not training data by themselves.
- **DINOv2-style embeddings**: character re-identification after boxes exist.

## Server role

6 CPU / 12GB RAM / 100GB NVMe is suitable for:

- dataset storage (if the subset fits)
- Label Studio/CVAT annotation
- format conversion
- benchmark evaluation
- ONNX inference
- hosting an optional inference API

It is **not** suitable for training YOLOX/SAM2/TransNetV2 to high accuracy. Use Kaggle/Colab/cloud GPU for training.

## Recommended starter mix

1. **comix_books_v0** subset: panel boxes + masks (CC0 claimed).
2. **Manga109-s** subset: manga domain, character/OCR labels (only with permission).
3. **20 user videos + 20 user comics**: held-out benchmark with manual labels.
4. **TransNetV2 pretrained**: shot detector baseline.
5. **OmniRoute**: vision-language analysis and script generation.

Do not train and test on the same pages/episodes. Keep a held-out test split.
