# Analysis Models: Current State and Recommended Roadmap

## What the app uses today

| Stage | Implementation | Type |
|---|---|---|
| Video shot detection | `PySceneDetect` `ContentDetector` | Classical computer vision |
| Comic/PDF panel slicing | OpenCV row-whitespace detection in `core/ingest_comic.py` | Classical computer vision |
| Video/comic understanding | Configured multimodal LLM via `generate_with_images` | Vision-language model |
| Anthropic default | `claude-3-5-sonnet-20241022` | API vision model |
| OpenAI default | `gpt-4o` | API vision model |
| Ollama | whatever vision model the user configures | Local vision model |
| Mock | `MockLLMProvider` | Test-only provider |
| Speech transcription | `faster-whisper` small | Speech recognition |

The app does **not** currently use YOLO.

Video ingestion takes one midpoint frame per detected scene. Comic/PDF ingestion slices the page into panels and sends each panel image to the vision provider.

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

## Recommended roadmap

### Phase 1 — keep the reliable baseline

- PySceneDetect for video cuts.
- OpenCV gutters for webtoon/comic panels.
- Claude/GPT-4o/Qwen-VL for understanding.
- Validate every segment and let the user correct it in Script Studio.

### Phase 2 — learned comic layout (optional backend)

- Add a pluggable `PanelDetector` interface.
- Ship YOLOX (Apache-2.0) weights trained on licensed manga data.
- Add SAM 2.1 refinement for irregular panels.
- Keep OpenCV as automatic fallback when the model is unavailable or low-confidence.

### Phase 3 — stronger video analysis

- Optional TransNetV2 shot detector.
- Multi-frame sampling per scene (beginning/middle/end) rather than one midpoint frame.
- Local Qwen2.5-VL option for offline analysis.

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
