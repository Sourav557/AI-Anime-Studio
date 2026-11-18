# Recap Copilot

An editing agent that operates the existing timeline through typed tools. It
does not generate stock footage and does not write raw FFmpeg commands.

## What works in this build

```text
Chat panel inside the editor
Project context: clips, tracks, durations, captions, style, constraints
Planner returns a JSON edit plan
Typed patch executor
Deterministic constraint verifier
Copilot mode: review, then Apply
Autopilot mode: apply and verify automatically
Undoable apply transaction
Durable agent session artifacts
DeepSeek, OpenAI, Anthropic, OmniRoute and Ollama provider routing
```

## How a request is processed

```text
User prompt
  ↓
Project context + style + constraint ledger
  ↓
Planner LLM (JSON only)
  ↓
Typed patch executor
  ↓
Constraint verifier
  ↓
Copilot review or autopilot apply
  ↓
Undo transaction + session artifacts
```

## Tools

```text
trim_clip
split_clip
move_clip
delete_clip
set_speed
set_volume
set_transition
add_caption
add_title
apply_effect
set_bus
```

## Example prompts

```text
Tighten the first 10 seconds and keep the hook under 3 seconds.
Make a 60-second version with fast pacing and bold captions.
Add a centered title at the start and remove captions after 30 seconds.
Shorten every shot longer than 4 seconds and keep it under 45 seconds.
```

## Providers and keys

Set the provider and model in Settings.

```text
Anthropic   ANTHROPIC_API_KEY
OpenAI      OPENAI_API_KEY
DeepSeek    DEEPSEEK_API_KEY
OmniRoute   OMNIROUTE_API_KEY + base URL
Ollama      no key; local model
```

DeepSeek uses:

```text
Base URL: https://api.deepseek.com/v1
Model:    deepseek-chat or deepseek-reasoner
```

The same configured provider is used for planning and chat. Vision critique is
not yet wired; do not expect the planner to judge frame composition.

## Coverage, blueprint and rhythm

Before the planner runs, the agent builds:

```text
coverage.json       story beats, characters, visual clips
blueprint.json      hook / setup / rising / climax / resolution
rhythm.json         BPM, target cut interval, ducking policy
series_memory.json  prior episodes, characters, continuity
spoiler_ledger.json blocked terms
```

Hook ranking uses segment hook scores, stakes keywords, exclamation/question
marks and short setup beats. The result records why the hook was chosen.

Rhythm detection decodes a timeline audio clip (music bus preferred), estimates
BPM from onset autocorrelation and returns beat times. If no audio is available,
it falls back to the style BPM and marks `bpm_source: style`.

Series memory lives at:

```text
<project folder>/.anime_ai_studio/series_memory.json
```

It contributes blocked spoiler terms to the constraint ledger.

The agent panel's **Series memory...** button edits series name, characters,
blocked terms, continuity notes and prior episodes. Autopilot loads the saved
ledger on the next run.

## Multi-episode continuity

Every run writes `continuity.json` and reports:

```text
Unknown characters not in series memory
Known characters absent from this episode
Duplicate episode name
Blocked spoiler terms found in the timeline
Base-track gaps longer than 1 second
```

Continuity warnings appear in the agent summary. Spoiler leaks are errors and
block the visual critic until repaired.

The plan prompt must follow the blueprint sections and rhythm plan. These
artifacts are saved with every run and shown in the chat summary.

## Visual critic

Enable **Visual critic (proxy render)** in the agent panel.

```text
Render a 360p proxy of the edited timeline
Sample 5 frames
Ask the vision model to score emotion, story, rhythm,
eye trace, screen direction and spatial continuity
Murch-weighted score
If verdict is revise or weighted score is below 6.5, autopilot plans a repair
The repaired cut is re-rendered and re-critiqued once
Critic output is saved as critic.json and critic_after.json
```

The critic is independent from the planner and is never asked to defend the
previous plan.

## Modes

### Copilot

```text
Agent plans and edits a copy of the timeline
Shows summary, changes and verifier issues
User clicks Apply
Apply is a single undoable transaction
```

### Autopilot

```text
Agent plans, applies and verifies
Repairs once if deterministic constraints fail
Applies the result automatically
Stops on plan/patch errors
```

Autopilot currently verifies duration, cuts, minimum shot length, missing media
and forbidden terms. It does not render a proxy or run a vision critic yet.

## Artifacts

Each run writes:

```text
.anime_ai_studio/agent_sessions/<timestamp>/
  brief.json
  coverage.json
  blueprint.json
  rhythm.json
  series_memory.json
  spoiler_ledger.json
  context.json
  plan.json
  result.json
  critic.json
  critic_after.json
  continuity.json
  repair_*.json
```

## End-to-end benchmark

Run:

```powershell
venv\Scripts\python.exe tools\agent_benchmark.py `
  --report dist\release\agent_benchmark.json
```

It runs three autopilot tasks against a synthetic timeline:

```text
tighten  -> 4.0s base track
caption  -> add a hook caption
title    -> add a centered title card
```

Each task renders a real 360p proxy, samples frames, runs the critic and writes
the full artifact set. The current deterministic-provider benchmark passes all
three tasks.

## Real DeepSeek test (2026-11-17)

DeepSeek planner with the real webtoon source:

```text
Provider: DeepSeek
Model:    deepseek-chat
Source:   qa_webtoon_live_demo.mp4
```

| Task | Time | Duration | Result |
|---|---:|---:|---|
| Tighten to 4s | 2.11s | 4.0s | PASS |
| Add caption | 1.47s | 6.0s | PASS |
| Add title | 0.91s | 6.0s | PASS |

All three tasks produced zero planner/patch/verifier issues. This confirms the
real planner path, typed patches, coverage, blueprint, rhythm, artifacts and
constraint verifier.

A second DeepSeek run enabled vision. Results:

```text
tighten  plan produced 6.0s instead of 4.0s; verifier caught it
captions proxy render failed (FFmpeg exit 3131621040)
title    critic returned revise with specific issues:
         no visual hook, static repeated images, caption overload,
         illegible source text, arbitrary cut rhythm
```

The title critique is genuine visual feedback from the model, not a fake pass.
The run is intentionally recorded as FAILED because the errors are real.

## Real Gemini test (2026-11-18)

```text
Provider: Gemini (Google AI Studio key)
Model:    gemini-flash-lite-latest
Source:   qa_webtoon_live_demo.mp4
```

All three edits executed and each was reviewed by the real vision critic:

| Task | Time | Duration | Critic |
|---|---:|---:|---|
| Tighten to 4s | 8.83s | 4.0s | revise |
| Add caption | 11.0s | 6.0s | revise |
| Add title | 17.0s | 6.0s | revise |

Critic findings:

```text
generic channel intro instead of a story hook
rigid 2.0s clip splits / mechanical pacing
watermark overlaps the visual frame
static pans for a fast pacing target
title text overlaps manga speech bubbles
vertical split and blurred background confuse eye trace
```

### Varied-duration rerun

After adding overlay safety, intro-aware hook ranking and rhythm verification,
the benchmark timeline was changed to varied clips:

```text
1.2s, 3.8s, 2.4s, 5.1s, 1.9s
```

The real Gemini rerun passed:

| Task | Time | Duration | Critic |
|---|---:|---:|---|
| Tighten to 4s | 20.8s | 4.0s | pass, 7.39/10 |
| Add caption | 9.0s | 14.4s | pass, 7.39/10 |
| Add title | 8.0s | 14.4s | pass, 7.39/10 |

Remaining notes are warnings only:

```text
center title at 72px may cover source art
large title card opens the cut; verify hook
```

That is the first real Gemini planner + real vision critic + repair run that
passes the benchmark.

## Real-provider findings (2026-11-17)

Local OmniRoute was used with real routed models.

```text
Planner: auto/claude-sonnet
Vision:  openrouter/nvidia/nemotron-3.5-super-vl:free
Source:  qa_webtoon_live_demo.mp4
```

Results:

```text
tighten  worked but missed 4.0s target by 0.67s; critic returned revise
captions planner returned non-JSON; critic returned malformed JSON
title    planner returned non-JSON
```

A direct `auto/pro-vision` model returned valid JSON on a short probe but
routed to an unsupported upstream on the full agent prompt. The local router
also reported cooldown/rate limits for free models.

The agent now retries once with a strict JSON instruction for both planner and
critic. This improves resilience but does not fix provider/model routing.

## Frame-quality fallback

If the vision model is unavailable, the agent can use a deterministic
frame-quality critic:

```text
brightness, contrast, colorfulness
near-black and blown-highlight ratio
frame-to-frame motion
```

It reports `backend: heuristic` and never claims to be a professional visual
critic.

## Current limitations

```text
BPM detection is monophonic-friendly and confidence-scored; dense mixes may be unreliable.
Series memory is a local JSON ledger, not a cloud service.
Continuity checks are rule-based, not visual identity recognition.
Critic feedback is frame-sampled, not full-motion review.
No comment/review server
Planner quality depends on the selected model
```

## Next steps

```text
Add critic-driven story repair
Add multi-episode visual continuity checks
Add evaluation bench with real recap tasks
```
