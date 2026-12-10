# StoryCore two-tier VLM pass — real episode

Episode: `Stranger Things - Tales from 85 - S01E03` (27.7 min, 461 shots)

## Tier 1 — SmolVLM-500M

12 evenly spaced shots. Real examples:

| Shot | Time | Description |
|---|---:|---|
| shot_00038 | 84.9s | Several characters in a snowy environment; one in a bright outfit appears to be in motion |
| shot_00076 | 162.4s | A creature with many arms and long curled pink/purple branches standing on a rock in a dark forest |
| shot_00114 | 238.8s | A giant alien creature with sharp teeth and a round body surrounded by purple/green plants |
| shot_00190 | 503.3s | Two animated characters, one curly-haired in a yellow/orange jacket, standing together |
| shot_00228 | 647.1s | A man holding a coin, focused expression, brown jacket and green shirt |
| shot_00380 | 1247.8s | A red-haired woman in a forest looking surprised, wearing a colorful jacket |
| shot_00418 | 1319.2s | Several people running toward a snow-covered house |

Output: `E:\Anime AI Studio Data\storycore_vision_bulk.json`

## Tier 2 — Qwen2.5-VL-3B

Two selected keyframes:

| Shot | Time | Description |
|---|---:|---|
| shot_00076 | 162.4s | A menacing glowing creature with tentacle-like appendages emerges from a dark forest, eyes glowing, preparing for battle |
| shot_00380 | 1247.8s | At night in a snowy forest, a red-haired character in a colorful beanie is comforted by a character in a yellow coat, while a third in purple watches |

Output: `E:\Anime AI Studio Data\storycore_vision_qwen.json`

## Measured cost

```text
SmolVLM-500M: ~30s per frame
Qwen2.5-VL-3B load: 745.7s
Qwen inference: 448.1s and 478.4s
```

## Decision

```text
SmolVLM-500M = bulk visual index
Qwen2.5-VL   = selected story-beat keyframes
```

A full 461-shot Qwen pass is not practical on CPU. A full 461-shot 500M pass is roughly 4 hours; representative sampling is the correct first implementation.
