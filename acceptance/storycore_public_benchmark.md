# StoryCore public-data benchmark

## Sources researched

- Hugging Face: [svjack/UniLumos_video_relight_anime_image_background](https://huggingface.co/datasets/svjack/UniLumos_video_relight_anime_image_background) — 19 anime clips used here.
- [Sakuga-42M](https://arxiv.org/abs/2405.07425) — 42M cartoon keyframes; the right corpus for large-scale shot/quality work.
- [Re-Anime600](https://openaccess.thecvf.com/content/CVPR2026W/AIGENS/html/Fargetta_Re-Anime600_A_Curated_Benchmark_Dataset_for_Anime_Video_Quality_Assessment_CVPRW_2026_paper.html) — 600 curated anime clips for quality/super-resolution.
- [AnimeCeleb](https://arxiv.org/abs/2111.07640) — large synthetic anime head dataset for identity work.
- Kaggle “Anime Dataset 20K Shows” — metadata only, no video; not usable for this benchmark.

## Dataset actually tested

```text
clips: 19
total size: 41.35 MB
total duration: 62.9 seconds
mean duration: 3.31 seconds
shots per clip: 1
```

This dataset is **single-shot relight clips**, not episodic anime. It cannot measure shot-boundary or scene-segmentation accuracy.

## Pipeline benchmark

```text
ingest all 19 clips: 5.1 s
shots: 19
scenes: 19
```

## 1,000-frame quality/throughput benchmark

```text
frames processed: 1,000
wall time: 34.14 s
throughput: 29.3 frames/s (CPU)
brightness p10: 0.354
brightness p50: 0.465
dark frames: 0.0%
sharpness p50: 1.000
soft frames: 0.0%
```

The dataset is bright and sharp, so the dark/soft filters are not stressed by it.

## Identity benchmark

ArcFace/InsightFace:

```text
model: buffalo_l
embedding: 512D
episode frame: 2 faces detected
scores: 0.889, 0.612
```

No named-identity accuracy is reported because this public set has no labeled identities.

## Self-adaptation and self-learning findings

Current adaptive behavior is rule-based:

```text
brightness threshold
sharpness threshold
duration/freeze logic
unique-shot constraint
```

It adapts per shot but does **not learn** from outcomes.

Feedback infrastructure exists:

```text
core/storycore/feedback.py
  accept/reject ratings
  per-shot bias
  ranker
```

But:

```text
ratings recorded: 0
trained preference model: none
```

Therefore the honest conclusion is:

> StoryCore currently self-adapts through quality gates and constrained planning. It does not self-learn yet.

## What a real large-scale evaluation needs

```text
Sakuga-42M / Re-Anime600 clips with ground-truth shot boundaries
full anime episodes with scene/beat annotations
labeled character identities (AnimeCeleb or cast references)
human recap ratings
GPU batch inference
```

Metrics:

```text
shot boundary F1
scene boundary F1
character ID top-1 / top-5
dark/soft rejection precision
script factuality
visual relevance
duration error
human overall score
```

## Conclusion

The engine processed all 19 public clips and 1,000 frames successfully. That is a real but small benchmark. It is not a “huge amount of data” test, and the dataset cannot validate episode-level shot/scene accuracy.

Self-learning is not demonstrated. The learning loop is implemented but has no human feedback data.
