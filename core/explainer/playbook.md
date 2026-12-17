# Explainer Playbook — trained rules for the episode explainer engine

This is the engine's training: rules + eval fixtures, not fine-tuning.
Every narration line and render decision is checked against this file.
The eval harness in tests/test_explainer.py asserts the checker catches
violations of the hard rules below.

## Audio: one voice only (hard rule)
- The explainer has exactly ONE speaking voice: our narration.
- Original episode dialogue under narration is a defect ("double sound"),
  even when quiet. Default original-audio mode is MUTE.
- Duck mode is opt-in ambience only: original audio at least 28-32 dB
  below narration during speech, dialogue band notched out, so no words
  are intelligible. BGM may duck musically; dialogue may not compete.
- Loudness-normalise after the mix (-16 LUFS, TP -1.5).

## Script structure
- Hook in the first 3 seconds: a question or the sharpest turn.
- Beats in story order with causal connectors (but, because of that,
  meanwhile, then). Each beat must advance cause -> effect.
- Cliffhanger last: end on the unresolved question, no summary/goodbye.
- Present tense, third person, character names from the bible only.
- 140-160 wpm; line length matched to the scene that plays under it.

## Grounding (hard rules)
- Every name, event and claim traces to that beat's dialogue/vision
  evidence. Invented names/numbers are rejected by the factuality gate.
- Whisper name variants are repaired phonetically against the bible
  (Cun/Kun -> Khun, Rack -> Rak, Bem -> Bam) before scripting.
- Fallback lines explain, never quote raw transcript: no shouty caps,
  no speaker-attribution fragments, sentence case, clean grammar.

## Anti-repetition (hard rule)
- No two beats may carry the same sentiment in near-identical words.
  Cross-beat token similarity >= 0.40 or a shared 4-word
  phrase triggers a rewrite; if the
  rewrite still repeats, the grounded fallback for that beat is used.
- Previous lines are a banned list in every per-beat prompt: do not
  reuse their opening, their key phrase, or their emotional beat.

## Captions and timing
- Karaoke phrases of 4-6 words, timed to measured TTS duration.
- Scene slice centres on the dialogue moment; narration refit uses
  measured TTS + 0.4 s breath. Final duration within ~15% of target.

## Vision budget
- Keyframes downscaled to 288 px wide for vision calls (image tokens
  dominate local-model time); importance-sampled with temporal
  coverage, ~1 per 20 s, capped at 48.

## Quality gates (v4, hard rules)
- Publishable is a measured claim, never a promise: weighted rubric
  (sync/story/narration/voice/audio/captions/editing/technical) must
  reach 8.5/10 with every dimension >= 7.0, zero critical flaws and
  at most two major flaws. Otherwise the output is labelled NOT
  publishable with the flaw list attached.
- Self-review loop: render -> audit the actual output (black/freeze/
  silence detection, loudness, caption timing, beat frames, narration
  transcription) -> repair (rewrite/shorten line, retrim slice,
  replace beat with evidence-backed shot) -> re-render, until gates
  pass, rounds run out, or a round stops improving.
- Sync: beats are clean 3-6 s single-action slices; narration verbs
  must match shot motion; playback speed stays >= 0.7x (shorten the
  line instead of slow-mo); slice starts at the action onset.
- Story: whole-film story map first; climax and ending must be
  shown; hook carries a question/stakes, never pure description;
  one consistent protagonist label across beats.
- Grammar: complete sentences only. Participle fragments ("The hero
  flying..."), agreement errors, doubled words and meta frame-talk
  are rejected and repaired deterministically.
