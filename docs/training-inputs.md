# Inputs Needed for Full Accuracy Work

There are two levels of “complete.”

## Level 1 — real vision and script quality (API path)

Provide one:

- `ANTHROPIC_API_KEY` with access to `claude-sonnet-5-5`
- `OPENAI_API_KEY` with access to `gpt-4o`, `gpt-4.1`, or `gpt-5.4`
- An OmniRoute endpoint and key (OpenAI-compatible)
- A working local Ollama vision model: `ollama pull qwen2.5vl:7b`

### OmniRoute

OmniRoute is supported as an OpenAI-compatible provider. The dashboard is
`http://localhost:20128/home`; the API base URL is
`http://localhost:20128/v1`.

Create a key in the OmniRoute dashboard, then store it **outside the repository**:

```powershell
New-Item -ItemType Directory -Force "$HOME\.omniroute" | Out-Null
Set-Content -Path "$HOME\.omniroute\api_key" -Value "PASTE_KEY" -NoNewline -Encoding ascii
```

The app reads `~/.omniroute/api_key` automatically. Alternatively use:

```powershell
setx OMNIROUTE_API_KEY "your-omniroute-key"
setx OMNIROUTE_BASE_URL "http://localhost:20128/v1"
```

Then restart the app/terminal.

In Settings choose **omniroute**, set the base URL to
`http://localhost:20128/v1`, and select a vision-capable model ID exposed by
your router. The tested default is `auto/vision`; `auto/best-vision` may route
to a browser-backed provider and fail with a 502 on some OmniRoute installs.

Test and list model IDs:

```powershell
venv\Scripts\python.exe tools\test_omniroute.py --base-url http://localhost:20128/v1
venv\Scripts\python.exe tools\test_omniroute.py --base-url http://localhost:20128/v1 --model YOUR_MODEL_ID
```

The probe does not print the API key.

Set keys as environment variables, not in chat and not in the repository:

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:OPENAI_API_KEY = "sk-..."
```

For persistence:

```powershell
setx ANTHROPIC_API_KEY "sk-ant-..."
setx OPENAI_API_KEY "sk-..."
```

Restart the app after `setx`. Then choose the provider and model in **Settings → AI provider**.

This path gives real multimodal analysis, OCR via the model's text reading, script writing, and rewrite feedback. It does **not** produce trained YOLOX/SAM2/TransNetV2 weights.

## Level 2 — trained perception models

### Hardware

Local training here is not practical: the machine has an **RTX 3050 Laptop GPU with 4GB VRAM**. That is enough for small inference experiments, not for serious YOLOX/SAM2/Qwen LoRA training.

Minimum:

- YOLOX / TransNetV2: 12–24GB NVIDIA GPU
- SAM2 refinement: 16–24GB
- Qwen2.5-VL LoRA: 24–80GB or cloud GPU

Use RunPod, Lambda, Vast.ai, or a workstation GPU.

### Data

- 10–50 anime episodes with shot-boundary timestamps.
- 100–200 comic chapters with panel boxes/masks and reading order.
- Character face/body crops and names.
- OCR text for manga panels.
- Approved narration paired with source beats.

Provide the media in a local folder with documented rights/permission. Do not commit copyrighted media to git.

### Annotation format

- Panels: COCO or YOLO format.
- Shots: JSON list of cut times or shot ranges.
- Characters: boxes + character ID.
- OCR: panel image + text.
- Script: JSONL from Script Studio **Export review data**.

### Weights

If you already have any of these, provide the files:

- YOLOX panel detector `.onnx` or PyTorch weights
- SAM2 checkpoint
- TransNetV2 checkpoint/ONNX

Otherwise we need the labelled data first, then we train.

### OCR runtime

Choose one:

- Tesseract installed with Japanese/English language data
- manga-ocr environment
- PaddleOCR environment

Provide its command path so it can be wired through `settings["ocr_command"]`.

## What I can do once you provide it

| You provide | I can complete |
|---|---|
| Anthropic/OpenAI key | Live structured vision analysis, script generation, rewrite quality, model selector validation |
| Ollama vision model | Fully local vision analysis |
| GPU + panel annotations | Train/evaluate YOLOX panel detector and produce ONNX weights |
| GPU + shot annotations | Fine-tune/evaluate TransNetV2 |
| OCR runtime | Real OCR text fused into analysis |
| Character boxes/names | Visual character tracking |
| Calibration labels | Calibrated panel confidence |
| Full 10/20 benchmark | Real F1/IoU/CER/factuality report |

## What cannot be done honestly without inputs

- Trained YOLOX/SAM2/TransNetV2 weights
- A real 10-video/20-chapter golden benchmark
- Calibrated confidence
- Visual character tracking
- Actual training runs

API keys alone do not solve these.
