# V12 flaw analysis -> V13 fixes

Measured from v12 reports (Sintel 45.2s rubric 5.09, Hero 52.2s 6.83;
manual ~7.5 / ~7-7.5, story coherence ~9/10 Sintel).

## Flaws
1. **Single static shot per line**: 10 lines = 10 shots, 4.5-5.2s each.
   Professional recaps cut picture every ~2s. Slow-motion on short
   shots (speed <0.7 flagged 4x Sintel, 7x Hero), freeze frames.
2. **Plain deterministic script**: synopsis sentences verbatim, past
   tense drift, no cliffhanger question, monotone sentence length,
   hook without stakes (Sintel), no causality (Hero).
3. **Flat voice**: one rate/pitch/style for every line, fixed 0.5s
   pause; BGM pad constant level, whoosh on every cut.
4. **Partial/abstract alignment**: reflection line over dragon
   close-up (abstract noun has no picture); dry-tree line 0.224,
   crash line margin -0.013; per-slice verification absent.
5. **Rubric miscalibrated for script-first**: sync=0 both films from
   evidence-text overlap and closed-vocab checks built for shot
   clauses; gender-churn false positives (Scales "him", old woman
   "she"); ending/climax checks blind to credits tail; fragment
   false positives from missing story verbs.
6. **Packaging**: description "Featuring ." (empty labels), hook
   "EXPLAINED FINALLY" generic, thumbnail not climax/hook aware,
   caption too wide/overlap.

## V13 fixes
- Multi-shot per story line: primary + up to 2 verified extras from
  the story-order window (same CLIP floor, >=0.20, long enough for
  ~1.0x speed), phrase-boundary cuts, sub-slice fallback.
- Script craft: present-tense polish, hook stakes, cliffhanger
  question, performance marks, deterministic script score; LLM
  prompt asks hook question/stakes/varied length.
- Voice performance per arc role (rate/pitch/pause), BGM climax
  swell envelope, whoosh only on role turns.
- Abstract lines search concrete face/reflection/reaction footage.
- Rubric script-first dimensions: alignment per slice, story arc,
  editing per-shot pace, voice dead-air per beat group, packaging
  description from story lines + climax/hook thumbnail.
