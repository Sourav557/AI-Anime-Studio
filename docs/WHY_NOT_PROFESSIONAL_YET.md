# Why the software can't give professional YouTube videos yet — root causes and fixes

Honest answer: the editing/rendering half is close. The
understanding half is capped by the model, and professional
recaps are never made blind. Three root causes:

## 1. The vision model is too small (the big one)

Every narration claim starts as a model looking at frames and
saying what is there. A free local 3B model on CPU misreads
people, counts, actions and identity. Verification (consensus
double-description, CLIP veto, shot-level clauses, training
eval) can only *discard* wrong facts — it cannot create correct
ones. That is why outputs got truthful but plain and short:
verification throws away 1/3 to 1/2 of candidates.

Professional recap channels use frontier vision models and/or a
human who watched the episode.

**Fix — quality tiers (v9, `core/explainer/tiers.py`):**
- **Draft**: free local 3B. Structure/preview only. The engine
  now refuses the word "publishable" on this tier unless a
  human approved the script.
- **Good**: local `qwen2.5vl:7b` on GPU (RTX 3050 4GB: tight
  but workable quantized; 6GB+ comfortable). More shots verify,
  richer clauses, real causality.
- **Professional**: BYOK cloud vision (OpenAI/Anthropic/Gemini/
  OpenRouter frontier model) + human review. Costs cents per
  episode in vision calls; this is what pro automation uses.
- The app auto-recommends a tier from detected GPU/VRAM and
  shows it before rendering.

## 2. No human in the loop

Premiere/CapCut/Filmora and every pro recap workflow have a
human approving the beat sheet: this shot, this line, cut that.
Fully automatic = nobody catches the one wrong line that makes
viewers click away.

**Fix — script review (v9):** engine stops after planning,
shows every shot thumbnail with its clause, role and
confidence; user edits clauses, swaps shots for verified
alternatives, drops shots, approves; only then it renders
(`--plan-only` / `--approved-plan`, review dialog in UI,
on by default).

## 3. Story knowledge is missing

A recap is not "what is visible" — it is why it matters: names,
stakes, what changed. Without dialogue, subtitles, a character
bible or a synopsis, any engine is guessing plot from pixels.
Hero (no dialogue) is the hardest possible test.

**Fixes already in:** dialogue transcription alignment,
embedded-subtitle extraction, character bible, synopsis as
central-question prior, story-coverage gates (beginning /
climax / ending must be shown), publishable blocked when no
story input exists. **Still needed from the user:** bible +
one-sentence synopsis per series (30 seconds of input), or a
dialogue-rich episode.

## What was NOT the problem

Rendering, captions, loudness, transitions, timeline editing,
export: measured at professional levels (loudnorm −16 LUFS,
karaoke captions, xfade grammar, 9:16 smart crop). Voice:
free local TTS is intelligible but not a pro narrator; BYOK
ElevenLabs/Azure or Kokoro lifts it. Music: procedural pad is a
placeholder; a licensed BGM track lifts perceived quality more
than any code change.

## The publishable recipe

1. 7B GPU model or BYOK cloud vision (tier ≥ good).
2. Character bible + synopsis, or dialogue-rich source.
3. Human approves the beat sheet (review dialog).
4. Licensed BGM + best available voice.
5. Quality gates pass (rubric ≥8.5, eval 17/17, CLIP sync).

Until 1–3 happen together, expect honest 6.5–7.5/10 drafts —
truthful, synced, well-edited, but not professional YouTube.
