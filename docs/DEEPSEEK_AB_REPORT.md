# DeepSeek Real-Provider A/B Report

Date: 2026-12-08
Build: `E:\Anime AI Studio Builds\AssembleCore147`
Provider: DeepSeek API, `deepseek-chat`
Source project: `acceptance/pilot_3min.json`
Judge: same provider, rubric JSON judge

OpenRouter was not used because no OpenRouter key exists in this environment.
The supplied DeepSeek key was used instead.

## Design

```text
10 prompts per run
Arm A: fresh project, no learned outcomes
Arm B: project seeded with:
         2 rejected set_transition examples ("too many wipes")
         2 accepted trim_clip examples ("keep it tight")
         skill weights credited in the same direction
2 independent runs
20 prompts per arm total
```

## Results

| Run | A accepted | B accepted | A score | B score |
|---|---:|---:|---:|---:|
| 5 | 3 / 10 | 6 / 10 | 4.1 | 6.0 |
| 6 | 4 / 10 | 3 / 10 | 5.1 | 4.4 |
| **Combined** | **7 / 20** | **9 / 20** | **4.6** | **5.2** |

```text
B won one run, lost the next.
Combined +2 acceptances and +0.6 score are not evidence of a reliable gain.
```

The A/B is confounded by:

```text
DeepSeek generation is stochastic.
The judge is the same model family, not an independent human.
Several prompts explicitly conflict with the seeded preference (wipes, speed ramps).
Only two runs exist.
```

## What did improve

```text
Explicit request now outranks learned preference.
On the "hard cuts only" prompt, B produced 0 transitions in both runs;
A produced 0 then 1.
The wipe prompt intentionally overrides learning; both arms produced 40 transitions.
```

That is correct precedence: a learned caution must not silently disobey an explicit
request.

## Real bugs found and fixed

```text
1. mute_fillers received model "default" and crashed the plan.
   fix: normalize "default" to base; unknown sizes remain tool errors.

2. One invalid step discarded every valid change in the plan.
   fix: agent applies valid steps, keeps partial work, reports the bad step.

3. Triple-overlapping captions survived pairwise repair.
   fix: sweep repair keeps the first caption and removes impossible collisions.

4. Learned preferences could conflict with explicit user intent.
   fix: planner prompt makes explicit request authoritative; conflict is noted.
```

## Honest conclusion

```text
The learning mechanism exists and changes prompts.
The real-provider A/B does not prove that it improves editorial quality.
The provider and judge variance is larger than the observed effect.
A meaningful test requires human-labeled acceptance over many prompts and
an independent judge, not 20 same-model calls.
```

## Evidence

```text
acceptance/deepseek_ab_round5_report.json
acceptance/deepseek_ab_round6_report.json
acceptance/deepseek_ab_summary.json
acceptance/deepseek_ab.log
```

## Next test

```text
50-100 prompts
human accept/reject labels
independent judge (different model or human)
same pinned model
same source project and constraints
measure acceptance delta with confidence interval
```

Until then, the correct claim is:

> The learning loop is implemented and stress-tested, but real-provider editorial
> improvement is not statistically demonstrated.
