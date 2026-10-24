# Perception Benchmark

This folder is for the golden set that must exist before we claim model accuracy.

Target starter set:

- 10 anime videos with shot-boundary timestamps
- 20 comic chapters with panel boxes/masks, reading order, and OCR text

Manifest shape:

```json
{
  "name": "starter-v1",
  "cases": [
    {
      "id": "ep01",
      "kind": "video",
      "media": "benchmarks/media/ep01.mp4",
      "shots": [0.0, 12.4, 31.2]
    },
    {
      "id": "chapter01",
      "kind": "comic",
      "media": "benchmarks/media/chapter01.pdf",
      "panels": [[0, 0, 800, 600], [0, 620, 800, 500]]
    }
  ]
}
```

Predictions are a separate JSON object keyed by case id:

```json
{
  "ep01": {"shots": [0.0, 12.2, 31.6]},
  "chapter01": {"panels": [[0, 0, 810, 610]]}
}
```

Commands:

```powershell
venv\Scripts\python.exe -m core.perception.benchmark benchmarks\manifest.json
venv\Scripts\python.exe -m core.perception.benchmark benchmarks\manifest.json --predictions benchmarks\predictions.json
```

Do not fill this with model predictions and call it ground truth. Annotate independently.
