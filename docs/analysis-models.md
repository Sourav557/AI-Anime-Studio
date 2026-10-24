# Analysis Models: Current State and Recommended Roadmap

## What the app uses today

| Stage | Implementation | Type |
|---|---|---|
| Video shot detection | `PySceneDetect` `ContentDetector` | Classical computer vision |
| Comic/PDF panel slicing | OpenCV row-whitespace detection in `core/ingest_comic.py` | Classical computer vision |
| Video/comic understanding | Configured multimodal LLM via `generate_with_images` | Vision-language model |
| Anthropic default | `claude-sonnet-5-5` | API vision model |
| OpenAI default | `gpt-4o` (selectable: `gpt-4.1`, `gpt-5.4`) | API vision model |
| Ollama default | `qwen2.5vl:7b` (selectable) | Local vision model |
| OmniRoute default | `auto/vision` (selectable; 577 models available) | OpenAI-compatible router |
| Model selector | Settings → AI provider → Vision model ID | Provider/model configuration |
| Mock | `MockLLMProvider` | Test-only provider |
| Speech transcription | `faster-whisper` small | Speech recognition |

The app does **not** currently use YOLO.

Video ingestion now samples **3 frames per detected scene** (start/middle/end region). Comic/PDF ingestion uses a confidence-scored OpenCV panel detector and sends each panel to the vision provider. The provider must return structured JSON: summary, characters, action, location, emotion, importance, and confidence.

## Implemented foundation

- `core/perception/schema.py` — validated `SceneAnalysis` JSON with confidence.
- `core/ai/analysis.py` — multi-frame sampling and structured analysis.
- `core/perception/panels.py` — `PanelDetector` interface, `PanelBox`, confidence-scored OpenCV backend, crop output.
- `core/perception/evaluation.py` — panel IoU/F1, shot-boundary F1, analysis coverage metrics.
- `core/perception/benchmark.py` — manifest validation and benchmark scoring CLI.
- `core/perception/dataset.py` — JSONL export of structured analysis, corrections, panel boxes, and approvals.
- `core/perception/shots.py` — PySceneDetect fallback plus optional TransNetV2 JSON-command backend.
- `core/perception/panels.py` — OpenCV fallback plus optional YOLOX/SAM2 JSON-command backend.
- `core/perception/ocr.py` — optional manga-OCR/PaddleOCR command backend; text is fused into analysis.
- `core/perception/characters.py` — character-name continuity across analyzed beats.
- `core/perception/calibration.py` — bin calibrator for panel confidence (requires calibration data).
- ASR dialogue is already fused into the analysis prompt.
- `Segment.analysis_data`, `analysis_confidence`, `panel_confidence`, `panel_bbox`, and `ocr_text` are persisted.
- Low-confidence analysis or panel crops are flagged in Script Studio.
- The Script Studio engine line reports the active model and detector.
- **Export review data** in Script Studio writes a JSONL fine-tuning dataset.

This is the foundation for a learned backend. It does not claim that YOLOX or SAM2 are trained or shipped.

### Enabling a learned backend

The model runtime stays outside the core app until validated:

```python
project.settings["shot_backend"] = "transnetv2"
project.settings["transnetv2_command"] = "python tools/transnetv2_wrapper.py"

project.settings["panel_backend"] = "yolox"
project.settings["panel_command"] = "python tools/panel_wrapper.py"
```

Each wrapper receives the media path and prints JSON:

```json
{"shots": [{"start": 0.0, "end": 3.4}]}
```

```json
{"panels": [{"x": 0, "y": 0, "width": 800, "height": 600, "confidence": 0.93}]}
```

The OpenCV/PySceneDetect paths remain the automatic fallback while no validated weights exist.

## Is YOLO the right choice for comic panels?

Not by itself, and not the Ultralytics distribution.

### Detection is not segmentation

YOLO-style models output bounding boxes. Comic panels are layout regions and are often irregular, overlapping, or borderless. A detector can propose panel rectangles, but a segmentation model is needed for masks.

### License constraint

Ultralytics YOLO (YOLOv8, YOLO11, YOLO-seg) is AGPL-3.0 or a paid Ultralytics Enterprise License. A proprietary commercial desktop app cannot ship it under AGPL without releasing the whole application under AGPL. This project's rule is permissive/LGPL dependencies only.

Alternative with a permissive license:

- **YOLOX** — Apache-2.0 object detector. Detection only, no segmentation head.
- **SAM 2.1** — Apache-2.0 promptable segmentation. Useful for refining boxes into masks.
- **Manga109 Annotations** — 109 manga volumes with frame/text/face/body annotations; academic use and a 87-volume industrial subset.

A practical comic pipeline would be:

```
OpenCV gutter pass
   ↓ (fast, deterministic, handles most webtoon pages)
YOLOX panel detector
   ↓ (only for irregular manga pages)
SAM 2.1 mask refinement
   ↓
vision-language model for story understanding
```

Training a panel detector requires a labeled manga dataset and a training/evaluation pipeline. Shipping COCO-pretrained YOLO weights would not reliably detect comic panels.

## Video analysis

Shot boundaries and story understanding are different problems.

### Shot boundaries

Current PySceneDetect is a good CPU-friendly baseline. **TransNetV2** is an Apache-2.0 neural shot-boundary detector and is a reasonable future upgrade for hard cuts, dissolves, and animation transitions.

YOLO is not the right tool for shot-boundary detection.

### Story/visual understanding

The configured multimodal LLM is the right layer. For local/offline use, **Qwen2.5-VL-7B-Instruct** is Apache-2.0 and supports image/video understanding. API providers (Claude/GPT-4o) are still the highest-quality option for nuanced anime recaps.

## Benchmark and training data

Validate a benchmark manifest:

```powershell
venv\Scripts\python.exe -m core.perception.benchmark benchmarks\manifest.json
```

Score predictions:

```powershell
venv\Scripts\python.exe -m core.perception.benchmark benchmarks\manifest.json --predictions benchmarks\predictions.json
```

The Script Studio **Export review data** button writes one JSONL record per segment, including:

- source and time range
- structured analysis and confidence
- panel box and panel confidence
- current narration
- whether the user edited it
- whether the script was approved

No copyrighted media is copied into the JSONL.

## Can we train our own models?

Yes, but not by training one giant model on the whole app. We should fine-tune specialist components and keep the pipeline orchestration separate.

| Component | Training approach | Data needed |
|---|---|---|
| Panel detector | Fine-tune YOLOX detector | Manga/comic pages with panel boxes; Manga109-Seg, eBDtheque, plus our own corrections |
| Panel mask refinement | Fine-tune or prompt SAM 2.1 | Panel boxes and masks |
| Shot detector | Fine-tune TransNetV2 | Anime episodes with shot-boundary timestamps |
| OCR | Use/fine-tune manga-ocr or PaddleOCR | Manga pages with text transcriptions |
| Character ID | Train embeddings/classifier on character crops | Labeled character faces/bodies |
| Scene understanding | Structured prompting, then LoRA fine-tune Qwen2.5-VL | Frames + verified structured scene facts |
| Narration | Prompt first; later LoRA on approved scripts | Source beat + approved narration pairs |

What is required:

1. **A golden dataset.** At least 20–50 episodes and 100–200 chapters, manually annotated for shots, panels, reading order, characters, OCR, and story facts.
2. **A correction loop.** User corrections must be exportable as training labels.
3. **GPU training.** YOLOX/SAM2/TransNetV2 can train on a single 12–24 GB GPU; Qwen2.5-VL LoRA needs a larger GPU or cloud.
4. **Evaluation before shipping.** A model that is not better on the benchmark is not promoted.
5. **License review.** YOLOX, SAM2, TransNetV2, and Qwen2.5-VL fit the permissive path; Ultralytics YOLO requires a commercial license.

We should **not** train from scratch. Fine-tune pretrained models.

## Recommended roadmap

### Phase 1 — reliable foundation (done)

- PySceneDetect for video cuts.
- Three-frame sampling per scene.
- Structured, confidence-scored analysis.
- OpenCV confidence-scored panel detector.
- Benchmark metrics and low-confidence review flags.
- Script Studio correction and approval workflow.

### Phase 2 — data and benchmark

- Build a golden set of videos/chapters with ground truth.
- Export human corrections into a training dataset.
- Add baseline scores for shots, panels, OCR, and structured analysis.
- Do this before adding YOLOX/SAM2; otherwise we cannot prove improvement.

### Phase 3 — learned comic layout

- Add YOLOX (Apache-2.0) weights trained on licensed manga data.
- Add SAM 2.1 refinement for irregular panels.
- Keep OpenCV as automatic fallback when the model is unavailable or low-confidence.

### Phase 4 — stronger video analysis

- Optional TransNetV2 shot detector.
- Begin/middle/end sampling is implemented; extend to event-aware keyframes.
- Add ASR/subtitle and OCR context.
- Local Qwen2.5-VL option for offline analysis.

### Phase 5 — character and story graph

- Character crop detection and DINOv2 embeddings.
- Character tracking across scenes.
- Structured story graph and factuality checks before narration.

### Do not do

- Do not ship Ultralytics YOLO without an enterprise license.
- Do not use a generic COCO YOLO model as a comic-panel detector.
- Do not replace deterministic panel/read-time checks with an LLM.

## References

- Ultralytics license: https://www.ultralytics.com/license
- YOLOX (Apache-2.0): https://pypi.org/project/yolox/
- SAM 2.1 (Apache-2.0): https://huggingface.co/facebook/sam2.1-hiera-tiny
- TransNetV2 (Apache-2.0): https://huggingface.co/Sn4kehead/TransNetV2
- Qwen2.5-VL (Apache-2.0): https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct
- Manga109 annotations: https://ar5iv.labs.arxiv.org/html/2005.04425
