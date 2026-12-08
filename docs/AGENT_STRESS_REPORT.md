# Agent Stress and Learning Report

Date: 2026-12-08
Build: `E:\Anime AI Studio Builds\AssembleCore147`

## Verdict

The agent stands up as a real, inspectable learning system:

```text
91 agent tests passed
546 full-project tests passed, 7 warnings
thread stress:      90/90 runs preserved under 6 threads
process stress:     20/20 runs preserved under 4 processes
benchmark:          first plan wipe -> learned trim, 7/8 accepted
weight movement:    transitions 1.00 -> 0.88, hook 1.00 -> 1.84
installed smoke:    PASS
```

It is not a retrained LLM and should not be marketed as one. It is outcome
learning over a typed editor: the next plan is influenced by explicit accepted
and rejected edits.

## Test matrix

| Condition | Result |
|---|---|
| corrupt learning JSON | recovered and rewrote valid state |
| corrupt skill JSON | recovered, defaults preserved |
| relative state paths | fixed and tested |
| two stores loaded before writes | runs merged, 2/2 preserved |
| stale store writes after a decision | decision preserved |
| six threads, 15 edits each | 90/90 runs, 90 decisions, no errors |
| four processes, 5 edits each | 20/20 runs |
| stale lock >30 s | lock stolen and cleaned |
| lock removal race | retry instead of PermissionError |
| malformed runs (`None`, `{}`, wrong types) | context survives, valid rows kept |
| 510 runs | capped at 500 |
| 40 accepts on one skill | weight saturates at 2.00 |
| 40 rejects on one skill | weight floors at 0.35 |
| tool-scoped credit | captions do not raise hook weight |
| concurrent skill libraries | separate skill changes merge |
| reset during merge | reset no longer undone |
| unknown custom tool | rejected with clear error |
| empty custom tool list | rejected |
| uppercase skill ID | case-insensitive lookup works |
| 10k request, 5k change, 5k note | bounded to 2k/300/1k |
| Unicode Hindi request/note | round-trips intact |
| 120 randomized runs | exact accepted/rejected counts persist |
| two projects in one folder | isolated per project |
| custom skill at 1.60 | appears in planner context/brief |
| rejected wipe | appears in next planner prompt |
| UI Apply bridge | accepts run and credits skills |
| UI Discard bridge | rejects run and penalizes skills |
| agent with no project path | no learning state written |
| every timeline tool | covered by at least one skill |
| bounded refinement rounds | round 2 observed and applied |
| repeated rejection notes | promoted to cautions after 2 occurrences |
| OpenRouter models endpoint | 471 models; IDs verified |
| OpenRouter missing key | clear error |
| OpenRouter dummy key | expected HTTP 401 |

## Failures found and fixed

```text
1. Relative paths crashed on empty dirname.
2. Concurrent saves shared one .tmp and lost data.
3. Windows raised PermissionError on lock open instead of FileExistsError.
4. Lock owner could delete the marker between failed open and exists check.
5. Two projects in one folder shared learning state.
6. Reset was silently merged back by the concurrency merge.
7. Oversized request/note/change text could bloat planner context.
8. Custom skills accepted unknown timeline tools.
9. Skill lookups were case-sensitive.
10. add_custom consumed generator tools before storing them.
```

## Benchmark

A deterministic taste-aware planner reads the learned preference block exactly
as a real planner would. A simulated editor rejects wipes and accepts trims.

```text
round 1: set_transition -> rejected, "too many wipes"
round 2: trim_clip      -> accepted
...
round 8: trim_clip      -> accepted
accepted: 7/8
```

Report: `acceptance/agent_learning_benchmark.json`

This demonstrates that feedback changes the next plan. It does not demonstrate
LLM editorial judgement; no real LLM API key was present in this environment.

## Real-provider A/B

```text
DeepSeek deepseek-chat, 10 prompts x 2 arms, two runs
Run 5: A 3/10, B 6/10
Run 6: A 4/10, B 3/10
Combined: A 7/20, B 9/20
Verdict: no reliable editorial gain; variance dominates
report: docs/DEEPSEEK_AB_REPORT.md
```

Real bugs found by this A/B:

```text
mute_fillers model "default" crashed
one invalid step discarded all valid edits
triple caption overlap survived repair
learned preference vs explicit request conflict
```

## OpenRouter

```text
provider:      openrouter
base:          https://openrouter.ai/api/v1
default:       openrouter/auto
key:           OPENROUTER_API_KEY, ~/.openrouter/api_key, or Settings
real quality:  not tested; no valid key in this environment
```

## What stands out

```text
project-isolated learning
cross-process safe atomic state
bounded, inspectable context
27 weighted craft skills
31 typed timeline tools
UI trainer plus CLI trainer
Apply/Discard feedback
regression tests for adversarial conditions
```

## What is still missing

```text
no neural fine-tuning
no automatic conversion of repeated notes into new rules
no multi-user or team style profile
no real-LLM A/B benchmark yet
no learned audio/visual taste model beyond explicit scores
```

## Commands

```powershell
python -m core.agent.training_cli --project "E:\Show\ep1.json" status
python -m core.agent.training_cli --project "E:\Show\ep1.json" runs --pending
python tools/agent_learning_benchmark.py
pytest -q tests/test_agent_brutal.py
```
