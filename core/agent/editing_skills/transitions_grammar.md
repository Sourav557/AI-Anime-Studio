# Transitions Grammar

A transition is punctuation. The style must say what kind of join this is;
using one fade everywhere says nothing.

## Canonical styles

`cut`, `dissolve`, `fadeblack`, `dipblack`, `flash`, `slideleft`,
`slideright`, `slideup`, `slidedown`, `wipeleft`, `wiperight`, `zoomin`,
`whip`. Legacy `fade` normalizes to `dissolve`.

## Beat-to-style mapping (incoming clip's beat)

| Beat / situation        | Style                | Duration |
|-------------------------|----------------------|----------|
| same scene, continuous  | cut                  | 0.00s    |
| first story boundary    | dissolve (short)     | 0.16s    |
| setup                   | dissolve / wipeleft  | 0.30/0.28s |
| scene change            | dissolve / wipeleft  | 0.35/0.30s |
| escalation / action     | whip / slideleft     | 0.22/0.28s |
| reveal                  | flash / zoomin       | 0.18/0.35s |
| hook entry              | zoomin               | 0.30s    |
| cliffhanger (final)     | fadeblack            | 0.45s    |
| time skip / act break   | dipblack             | 0.40s    |

Alternate within a row by boundary parity so the same beat twice in a row
does not produce the same join twice.

## Hard rules

- Never repeat the same non-cut style on adjacent boundaries. If the
  grammar picks the previous style again, rotate to that beat's alternate.
- Hard cuts are the default inside a scene; a dissolve inside continuous
  action reads as a mistake.
- The final boundary into the cliffhanger beat is `fadeblack` (or
  `dipblack`); never end a recap on a whip or a flash.
- Flash is reserved for reveals/shocks: at most one flash per ~20s, and
  never two boundaries in a row.
- Directional styles (slide/wipe) follow screen direction: a character
  exiting right enters with `slideleft` energy, not against it.
- Duration scales with meaning: 0.16-0.22s for energy, 0.28-0.35s for
  orientation, 0.40-0.45s for act breaks and the ending. A transition
  longer than 0.5s in a recap is a scene, not a join.

## Sound pairing

- Whip/slide joins may carry a whoosh; reveal flash and cliffhanger
  fadeblack carry an impact/hit on the boundary frame (see audio playbook).
- Do not put an SFX hit on a plain cut inside a scene.
