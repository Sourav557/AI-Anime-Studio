# UI/UX Skill Sources

Downloaded for the Anime AI Studio desktop UI/UX plan. All three are MIT licensed.

## Desktop Taste Skills 0.1.0

```text
skills/vendor/package/skills/desktop-router/
```

Windows/macOS desktop UI/UX router with 13 sub-skills. Entry point:

```text
skills/vendor/package/skills/desktop-router/SKILL.md
```

Used for Desktop Read, audit, redesign, native feel, and QA.

## dsh-ux-designer 1.0.0

```text
skills/vendor/dsh-ux-designer/
```

A DSH agent preset and `subagent_ux` bundle. It is not installed into the running profile;
its audit → directions → measure-and-fix process is adopted in
`docs/UI_UX_SYSTEM.md`. Its HTML/CSS build target is not used because the product is
PySide6 desktop.

## UI UX Pro Max

```text
skills/vendor/ui-ux-pro-max/
```

Searchable design intelligence. Example queries used for the plan:

```powershell
venv\Scripts\python.exe `
  skills/vendor/ui-ux-pro-max/src/ui-ux-pro-max/scripts/search.py `
  "professional AI video editor desktop timeline workbench Windows" `
  --domain product

venv\Scripts\python.exe `
  skills/vendor/ui-ux-pro-max/src/ui-ux-pro-max/scripts/search.py `
  "professional desktop editor layout" `
  --stack pyside6-qss
```

## Use in this repository

```text
read docs/UI_UX_SYSTEM.md first
read desktop-router/SKILL.md, then the routed sub-skill
use ui-ux-pro-max search data as evidence
do not copy screenshots, marketing pages or web-only patterns
```

## Licenses

```text
Desktop Taste Skills: MIT, Copyright (c) 2026 elf077
dsh-ux-designer:      MIT, Copyright maxisoft-git
UI UX Pro Max:        MIT, Copyright (c) 2024 Next Level Builder
```

See each package's `LICENSE` file.
