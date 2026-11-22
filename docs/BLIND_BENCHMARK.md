# Blind Edit Benchmark

The release gate for editing quality is human, not algorithmic.

## Package

```powershell
venv\Scripts\python.exe tools\blind_benchmark.py `
  acceptance\webtoon_ch1_story.json `
  --out acceptance\blind_benchmark
```

The package contains:

```text
A.mp4                  anonymous version A
B.mp4                  anonymous version B
mapping.key.json       hidden mapping; do not show reviewers
rating_form.csv        three reviewer rows, 0–10 scores
report.json            objective metrics and PENDING status
README.md              review instructions
```

## Gate

```text
Three reviewers
Watch both versions fully
Score story, pacing, visual, audio, overall 0–10
Target Auto Edit overall >= 8.0
Auto Edit preferred by at least 2 of 3 reviewers
```

Until the form is filled, the status is:

```text
PENDING_HUMAN_REVIEW
```

No AI-generated rating is accepted as a substitute.

## Current objective baseline

```text
Raw:       11 clips, 0 captions, 0 transitions, 5.0s hook
Auto Edit: 12 clips, 23 captions, 12 transitions, 1.25s hook
Gaps:      0.0s both
Output:    1080 × 1920
```

The objective metrics prove the mechanics changed. They do not prove the edit
is good. Story, taste, pacing and retention require the human form.

## Release rule

Do not market an “8/10 professional edit” until:

```text
rating_form.csv has three completed reviews
the target is met
the mapping has been checked after review
the same benchmark passes on at least three different episodes
```
