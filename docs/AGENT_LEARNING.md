# Self-Improving Editor Agent

Stress results: `docs/AGENT_STRESS_REPORT.md`.

This is the in-house editing agent, built on Anime AI Studio's own timeline tools.
It does not depend on third-party agent skills.

## What "self-improving" means here

The agent does **not** retrain an LLM's weights. It learns a project's editorial
taste through explicit outcomes:

```text
request
  -> weighted skill brief + accepted/rejected examples
  -> JSON edit plan over typed timeline tools
  -> deterministic patch + verifier + optional visual critic
  -> bounded refinement round (Autopilot: up to 2 rounds)
  -> editor clicks Apply or Discard
  -> outcome is stored and skill weights move
  -> the next plan receives different guidance
```

This is inspectable, reversible and local. No hidden behaviour is baked into a
prompt.

## Files

```text
core/agent/skills.py        weighted craft rules, per-project skill library
core/agent/learning.py      accepted/rejected outcomes and planner context
core/agent/agent.py         injects learning into the planner, records each run
core/agent/planner.py       planner prompt carries skills and learned preferences
core/agent/training_cli.py  status, teach, weight, accept, reject
ui/components/timeline_editor.py
                            Agent > Skills trainer, Apply/Discard feedback
tests/test_agent_learning.py
tests/test_agent_learning_loop.py
```

Project-local state, stored beside the project JSON:

```text
.anime_ai_studio/<project>.editor_skills.json
.anime_ai_studio/<project>.agent_learning.json
.anime_ai_studio/agent_sessions/<timestamp>/
```

## Skill library

27 built-in professional skills cover story, hook, rhythm, continuity, audio,
coverage, music, finishing, captions, transitions, montage, sound design, mix,
color, motion, multicam, accessibility, organization, delivery, reframing,
speed, titles, B-roll and beat sync.

Each skill has:

```text
id
category
instruction
timeline tools that exercise it
weight (0.35 .. 2.00)
accepted / rejected counts
```

When an edit is accepted, every skill whose tools appear in the plan gains
weight. When it is rejected, those skills lose weight. The planner receives
the highest-weighted skills, the latest accepted/rejected examples, and
repeated rejection notes promoted to cautions after they occur twice.

## Using it in the app

```text
Assemble -> AI / Agent -> Skills
  inspect every skill, category, weight and accepted/rejected count
  Teach skill... adds a project-specific rule
  Reset weights returns all weights to 1.00

Agent run
  Apply   -> accepted outcome, skills credited
  Discard -> rejected outcome, skills penalized
```

Autopilot still verifies changes, but the Apply decision is what teaches the
agent.

## OpenRouter

```text
provider:      OpenRouter
base URL:      https://openrouter.ai/api/v1
default model: openrouter/auto
key:           OPENROUTER_API_KEY or ~/.openrouter/api_key
```

OpenRouter is an OpenAI-compatible provider with vision support on selected
models. Choose it in Settings or New Project, then set a model available to your
account. See `docs/AGENT_PROVIDER_TEST.md`.

## Training from the command line

```powershell
python -m core.agent.training_cli --project "E:\Show\ep1.json" status
python -m core.agent.training_cli --project "E:\Show\ep1.json" runs --pending

python -m core.agent.training_cli --project "E:\Show\ep1.json" teach `
  --id "comic-punch" `
  --instruction "Punch in on the strongest panel line, then hold for one beat." `
  --tools set_keyframes,trim_clip --category Comic

python -m core.agent.training_cli --project "E:\Show\ep1.json" weight `
  --id hook --value 1.4

python -m core.agent.training_cli --project "E:\Show\ep1.json" accept `
  --run-id run_ab12cd34ef56 --note "kept the reaction shot"

python -m core.agent.training_cli --project "E:\Show\ep1.json" reject `
  --run-id run_ab12cd34ef56 --note "too many transitions"

python -m core.agent.training_cli --project "E:\Show\ep1.json" reset
```

## Learning benchmark

A deterministic simulated editor rejects wipes and accepts trims. The fake
planner reads the learned-preference block exactly as a real planner would.

```text
first plan:          set_transition  -> rejected ("too many wipes")
last plan:           trim_clip       -> accepted
accepted:            7 / 8 rounds
transition weight:   0.88
hook weight:         1.84
report:              acceptance/agent_learning_benchmark.json
```

This proves context adaptation, not LLM quality. A real provider still supplies
the language reasoning.

## Verification

```text
tests/test_agent_learning.py        persistence, reward, recall, custom skills
tests/test_agent_learning_loop.py   agent run -> pending outcome -> feedback
tests/test_agent.py                 existing planner/patch/verify behaviour
agent test group                    83+ passed
threaded writers                    90/90 runs preserved
separate-process writers            20/20 runs preserved
per-project isolation               tested
concurrent reset                    tested
```

## Boundaries

```text
learning is per project, not global
notes are stored but not yet turned into new rules automatically
custom skills are created explicitly in the trainer or CLI
no third-party skill package is required
no API call is needed to inspect or edit learned state
```
