# Audio: Narration, Music, SFX

Dialogue first, music second, effects as punctuation. If narration is not
effortlessly intelligible, nothing else matters.

## J-cuts and L-cuts (narration attach)

- Pair each narration clip to its picture clip in order.
- J-cut: narration starts ~0.10s before its picture arrives, so the voice
  leads the eye across the join. The first line starts exactly on picture.
- L-cut tail: narration may ring ~0.12s past its picture into the next
  shot; never leave a hole of silence between lines.
- Voice fades: 0.08s in, 0.08s out per line to avoid clicks.
- If voice runs longer than picture, extend picture; never truncate or
  speed speech. If picture runs much longer than voice, trim picture to
  voice + 0.12s (subject to the 2.0s pacing floor).

## Music bed and ducking

- One continuous music bed under the whole recap, volume ~0.10.
- Duck under narration by -12 dB: `duck_level = 0.25` (10^(-12/20) ~ 0.25).
  Music returns to bed level in narration gaps; it never competes with a
  line and never pumps audibly between short lines.
- Mood match: escalation/action recaps take a driving bed, emotion/setup
  recaps take a quiet bed. Choose deterministically from the local library
  (`assets/music/`) when the project has no bed configured, and record the
  choice in project settings so renders are reproducible.
- If a music clip already exists, keep it and only fix ducking to 0.25.

## SFX hits

- Place an impact/cinematic hit exactly on reveal and cliffhanger
  boundaries (the incoming clip's first frame), volume ~0.45, trimmed to
  at most ~1.6s so the tail does not bury the next line.
- Rotate through the local hit library (`assets/sfx/cinematic-hits/`,
  `assets/sfx/impacts/`) deterministically by boundary index; the same
  hit twice in a row reads as a template.
- Whooshes belong to whip/slide transitions only; risers lead into a
  reveal, never under dialogue.
- No SFX on plain same-scene cuts, no hit under the hook title, and at
  most one hit per boundary.

## Mix hygiene

- Keep peaks below clipping; normalize loudness at delivery.
- Preserve intentional pauses (emotion, comic timing); remove dead air.
- Room tone/ambience stays continuous across cuts inside a scene.
