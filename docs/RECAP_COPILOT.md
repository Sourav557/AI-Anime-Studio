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
  context.json
  plan.json
  result.json
  repair_*.json
```

## Current limitations

```text
No frame-level vision critic
No proxy-render feedback loop
No music beat analysis
No multi-episode story memory yet
No comment/review server
Planner quality depends on the selected model
```

## Next steps

```text
Add independent vision critic on rendered proxy frames
Add coverage map and story blueprint stage
Add music/rhythm planning
Add series memory and spoiler ledger
Add evaluation bench with real recap tasks
```
