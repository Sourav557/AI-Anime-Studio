# StoryCore VLM comparison (real episode frame, CPU)

| Model | Load | Inference/frame | Quality |
|---|---:|---:|---|
| SmolVLM-256M | 28.8s | 44.6s | Generic, repeated descriptions |
| SmolVLM-500M | 53.4s | ~30s | Better, still repeats some shots |
| Qwen2.5-VL-3B | 426.7s | 455.0s | Specific and usable; too slow for bulk CPU |

Qwen2.5-VL-3B real output:

> In the anime frame, a character is seen running through a dark, fiery tunnel with intense red lighting, suggesting a sense of urgency or danger.

Decision: use SmolVLM-500M for bulk shot descriptions and Qwen2.5-VL only for selected keyframes or GPU runs.
