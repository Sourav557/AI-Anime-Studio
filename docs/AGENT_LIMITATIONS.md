# Video Editor Agent: Honest Limitations

The agent is a real orchestration and learning system around a language/vision
provider. It is not a self-contained director and it is not a fine-tuned model.

## Provider dependency

The agent cannot invent a new edit plan without a provider. The provider is the
reasoning engine; our code supplies tools, constraints, verification, memory,
skill weights, undo and learning.

```text
strong provider  -> better interpretation and frame judgement
weak provider    -> generic plans, worse JSON discipline
no provider      -> deterministic Auto Edit or mock only
```

OpenRouter `auto` also means the routed model can change between calls, so the
same request may produce different plans.

## Learning limitations

```text
1. It is outcome learning, not neural fine-tuning.
2. Credit assignment is tool-level, not shot-level.
3. A plan using trim + transition credits both when only trim was liked.
4. Repeated rejection notes become bounded cautions after two occurrences;
   arbitrary notes are still not converted into custom rules.
5. Custom rules must be taught explicitly in the trainer or CLI.
6. Learning is per project; it does not transfer to another series.
7. Only the last 500 runs are retained.
8. A run with no Apply/Discard decision stays pending and teaches nothing.
9. The editor's single decision is the only reward signal.
10. No audience retention, watch time or A/B platform feedback is used.
```

## Editorial limitations

```text
The tool set is finite: 31 timeline operations, no arbitrary VFX or graphics.
Native now uses frame metrics and face candidates for conservative decisions.
Visual critic is optional and off by default; native uses local frame metrics,
not semantic story vision.
Story understanding is only as good as the source analysis and provider.
The agent does not watch the final exported file unless a critic pass is run;
Autopilot now performs up to two bounded refinement rounds.
No automatic loudness/QC loop on the exported MP4 yet.
No real-time collaboration or multi-editor taste profile.
No guarantee of JSON; invalid output gets one retry and then fails.
Real-provider A/B did not prove a reliable editorial gain (see DEEPSEEK_AB_REPORT).
```

## Safety and data

```text
Learned notes and requests are stored locally beside the project.
Provider calls send the prompt (and frames if visual critic is enabled) off-device.
Prompt injection through project text remains a provider-level risk.
No third-party agent skill package is used.
```

## What is genuinely strong

```text
project-isolated learning
cross-process-safe atomic state
bounded context
27 weighted craft skills
31 typed timeline tools
UI trainer and CLI trainer
Apply/Discard feedback
adversarial tests, concurrency tests and undoable edits
```

## Verdict

```text
Engineering around the agent: strong.
Autonomous professional editor: not yet.
Real-world editorial quality: depends on provider and visual critic.
```

The next honest milestone is a real OpenRouter key and a 20-request A/B:
fresh project versus learned project, measured by first-plan acceptance,
repair count and critic score.
