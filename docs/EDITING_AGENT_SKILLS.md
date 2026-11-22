# Editing Agent Skills

The Auto Edit pass and the LLM planner share one craft brief in
`core/agent/skills.py`.

## Research used

- [Video edit recipes: J-cuts, match cuts, speed ramps, captions and CTAs](https://github.com/varghq/skills)
- [Editing montage: structure, timing and QA for generated/mixed-media edits](https://skills.rest/skill/editing-montage)
- [Strategic Retention Editing framework](https://www.linkedin.com/posts/isa-abuhuseina_the-strategic-retention-editing-framework-activity-7438209092189319168-JOCE)
- [Pattern-interrupt technique for short-form video](https://www.capcut.com/create/pattern-interrupt-technique-short-form-video)

## Rules encoded

```text
Hook in the first 1-3 seconds
Story beat = goal, obstacle, consequence or revelation
Vary shot length; do not cut on every beat
Preserve reaction shots and performance
Respect 180-degree line, 30-degree rule, eye trace and screen direction
J-cut / L-cut for audio leads and tails
Duck music under narration
Captions inside safe areas, one idea per line
Hard cuts by default; transitions only when motivated
Close dead air and normalize loudness at the finish
```

## Auto Edit behaviour

```text
close_gaps()          Ripple the video track to remove dead air
attach_narration()    Start each voice clip with its picture and trim tails
add_hook_title()      Add one restrained opening title
auto_edit()           Add short fades to the first cuts
                      Set blur fill, loudness normalization and music ducking
```

The same rules are injected into the LLM planner in
`core/agent/planner.py`, so a real provider plans with the same craft
vocabulary instead of improvising.

## Render fix

The canonical renderer now defaults to `frame_fill="blur"` and uses a
transparent foreground pad. Previously it padded with opaque black, which
covered the blurred bed and produced black side bars.

## Remaining limits

```text
Auto Edit is a safe first pass, not a substitute for a human edit
It closes gaps and adds a hook, but it does not invent missing coverage
Real story judgement still depends on the provider and source quality
```
