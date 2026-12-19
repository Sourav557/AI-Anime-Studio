# Motion, Color, Captions

Still panels must feel filmed, graded, and readable on a phone.

## Panel motion (Ken Burns with intent)

- Reveal / cliffhanger: punch-in zoom 1.00 -> 1.12 across the shot. The
  push says "look closer, this matters". One punch-in per beat.
- Emotion (tears, promise, memory, goodbye): slow push 1.00 -> 1.05.
  Gentle, no pan, no rotation.
- Action / escalation: directional pan (about +/-14px across the shot)
  over a 1.08 base scale so edges never show; direction alternates and
  follows screen movement.
- Setup / same scene: alternate slow zoom-in (1.00 -> 1.05) and zoom-out
  (1.05 -> 1.00) with a small +/-10px drift so consecutive panels do not
  move identically.
- Never move so fast that low-resolution art smears; motion is a nudge,
  not a camera move. Keep faces and source lettering inside frame.

## Color pop

- Base grade for panels: contrast 1.08, saturation 1.12, brightness +0.02.
  Reveal/cliffhanger beats go slightly stronger: contrast 1.12,
  saturation 1.18.
- Stay inside delivery clamps: contrast 0.85-1.20, saturation 0.80-1.30,
  brightness -0.12..+0.12. Correct before grading; keep skin tones and a
  restrained palette per act.
- Never flatten a deliberate existing grade: only raise values that sit
  below the pop targets.

## Captions and titles

- Max 42 characters per caption line, one idea per line, inside the safe
  area (`caption_safe_area`), high contrast, never covering faces or
  source text.
- Captions show the narration viewers hear; chunk long lines at sentence
  boundaries first, then wrap at 42 chars, timed across their shot.
- Caption timing follows picture after pacing: when a shot moves, its
  captions move with it. No caption overlaps the next; trim the earlier
  caption rather than stacking.
- Titles (hook, re-hook, ending) share the safe area, one per idea, and
  leave before they compete with the next beat: hook ~2.2s, re-hook
  ~1.8s, ending title over the final ~1.6s.

## Speed ramps (picture only)

- Bounds 0.5x-2.0x; action emphasis 1.10-1.25x, impact slow-motion
  0.5-0.75x. Dialogue and narration timing never change speed.
