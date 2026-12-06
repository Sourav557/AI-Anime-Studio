# UI/UX Skill Sources and Audit

## Selected GitHub sources

1. [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)
   MIT. Broad design-system generator: styles, palettes, typography, UX rules.
   Best for palette/type/structure decisions and a pre-delivery checklist.
   Web-oriented; desktop Qt needs manual translation.

2. [anthropics/skills — frontend-design](https://github.com/anthropics/skills)
   Official design-taste guidance: distinctive direction, typography, restraint,
   avoiding templated/AI-default looks.

3. [bergside/awesome-design-skills](https://github.com/bergside/awesome-design-skills)
   Catalog of DESIGN.md/SKILL.md design systems; useful reference library.

4. [arjanchaudharyy/wellmade](https://github.com/arjanchaudharyy/wellmade)
   Craft skills for UI, copy, motion and shipping quality.

## Recommendation

Use **UI UX Pro Max** for tokens/checklists and **Anthropic frontend-design** for taste.
Do not install either into the runtime; they are authoring tools.

## Applied checklist

```text
contrast             muted text checked
focus visibility     button/tool focus ring added
responsive           1280 / 1440 / 1920 verified
truncation           workspace/media controls fixed
empty states         media bin and timeline have guidance
icons                unicode glyphs still used in toolbar (next)
typography           Segoe UI system stack (next: bundle Inter)
motion               minimal, no decorative motion
```

## Remaining UI work

```text
replace unicode toolbar glyphs with SVG icons
bundle one licensed typeface and set a deliberate scale
audit every tab stop and keyboard path
light theme or explicit dark-only positioning
```

## Verification command

```powershell
venv\Scripts\python.exe -m pytest -q tests\test_design_system.py
```
