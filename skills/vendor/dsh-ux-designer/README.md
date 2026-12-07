# UX/UI designer

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![DSH >= 0.2.2-rc.1](https://img.shields.io/badge/DSH-%3E%3D0.2.2--rc.1-blue.svg)](package.json)

UX/UI designer is a DeepSeek Harness bundle with one agent preset and one delegation tool. The preset, `UX/UI дизайнер` (id `ux`, order 1.6), appears in the session preset list and composes a designer persona with DSH's own tools, the Design Studio rows and the design skills the persona names. The tool `subagent_ux` starts a child agent on that preset from any session mode. The bundle contains no Host or Client JavaScript: it adds no sidebar row, panel or settings page, and it does not install skills, models or the Design Studio — it only declares Loader rows in `cordis.patch.yml`.

## What it adds

| Row | Effect |
| --- | --- |
| Agent preset `ux` — `UX/UI дизайнер`, order 1.6 | A session preset that audits an existing interface and designs a new one: the designer persona plus DSH's filesystem, search, jobs, todo, ask-user, present and web tools, the skill tools, compaction, and the Design Studio rows. |
| `subagent_ux` | A `@deepseek-ai/dsh-tool-subagent` row with `agentPreset: ux`; it starts a child agent on the preset from any mode. `agent_preset` accepts `ux`. |
| Loader rows `preset-ux`, `tool-subagent-ux` | Two inserted rows in `cordis.patch.yml`. No Host entry, no `dsh.client`, no sidebar row or page. |

## Install

DSH 0.2.2-rc.1 or newer.

**In DSH.** **Plugins → Add plugin** with the installation spec `github:maxisoft-git/dsh-ux-designer`. The plugin manager installs it for the whole profile; a new session picks it up.

**From a checkout.** `git clone https://github.com/maxisoft-git/dsh-ux-designer.git`, then install that absolute directory with **Plugins → Add plugin**.

## Use

1. Install the bundle as described above and make sure it is enabled in **Plugins**.
2. Start a new session and choose `UX/UI дизайнер` in the session preset list. The preset brings its own designer toolset; the persona loads the skills it needs before it starts: `ux-heuristics`, `accessibility` and `refactoring-ui` for an audit, `ui-design` plus one of `ui-ux-pro-max` or `design-taste-frontend` for a new design.
3. For an audit, give the page or the HTML file. The agent inspects the real page — with the profile's browser tools, or through `preview_page` on the file and `check_design` at 375, 768 and 1440 — and reports each problem as a CSS selector with the measured number, what the user loses and a fix, ranked by severity.
4. For a new design, the agent asks the two or three questions that change the result, shows two or three directions of one key screen with palette, type and a one-line rationale each, then builds the chosen direction as HTML/CSS driven by design tokens. It calls `preview_page` after the first screen, `check_design` and `look_design` after each change, and stops after at most three measure-and-fix rounds.
5. From any mode, delegate a self-contained task to the same designer:

   ```text
   subagent_ux(
     description="Audit the checkout form",
     prompt="Self-contained brief: the page URL, what to audit, what to return.",
     agent_preset="ux"
   )
   ```

6. The child agent does not see the parent conversation, so the brief must carry everything it needs. The result arrives as a completion notification with what was done, the file paths, the key decisions and what is still open.

## Configuration

There are no profile configuration keys. The two Loader rows and the preset's plugin list are fixed in this bundle's `cordis.patch.yml`; changing the persona, the tools or the allowed delegation presets means editing that file and installing the bundle again.

| Key | Default | Meaning | Where it is stored |
| --- | --- | --- | --- |
| — | — | No configuration keys. | `cordis.patch.yml`, rows `preset-ux` and `tool-subagent-ux` |

## Data and network

The bundle has no runtime code: it starts no request and stores nothing by itself. Everything that can reach the network comes from the plugins its preset composes, each with its own data flow:

- `@deepseek-ai/dsh-tool-web` is enabled in the preset with `fetch: true`. When the model searches or fetches a page on this preset, DSH sends the query to its configured search provider and requests the URL — it is DSH's own web tool, enabled by the preset. Removing the `tool-web` row from the preset takes it out of the designer.
- `dsh-design-studio/tool` and `dsh-design-studio/skill` render the preview in the local GUI and measure pages with a local headless browser; that bundle documents its own data flow.
- The filesystem, search and jobs tools act on this machine, inside the session the agent works in.
- The bundle writes no files, keeps no cache and has no telemetry.

To switch the whole bundle off, disable it in **Plugins**: the preset and `subagent_ux` disappear with the rows.

## Security

[SECURITY.md](SECURITY.md) covers how to report a vulnerability, the supported versions and the process. The per-plugin report — what it reads, what leaves the machine, which services and paths it uses — is in [SECURITY-AUDIT.md](SECURITY-AUDIT.md).

The preset runs with the permissions of the DSH process, so its tools can read and write files in the session. It has no shell tools. Report privately through GitHub Security Advisories at <https://github.com/maxisoft-git/dsh-ux-designer/security/advisories/new>; please do not open a public issue for a vulnerability.

## Requirements

- DSH 0.2.2-rc.1 or newer (`engines.dsh` in `package.json`).
- Node.js 22.19.0 or newer (`engines.node`); the bundle itself ships no JavaScript runtime code.
- The `dsh-design-studio` bundle installed in the same profile: the preset includes its rows `dsh-design-studio/tool` and `dsh-design-studio/skill`, which provide `preview_page`, `check_design`, `look_design`, `compare_design`, `handoff_design` and the `ui-design` skill.
- The skills the persona names in the profile's skill catalog: `ux-heuristics`, `accessibility`, `refactoring-ui`, `ui-ux-pro-max`, `design-taste-frontend`, `ui-design`.

## Development

```sh
npm run verify       # node scripts/verify-bundle.mjs
```

There is no build step, no test script and no dependency. `scripts/verify-bundle.mjs` is the CI gate: manifest shape, `dsh.bundle.patch`, the `locale/en.json`, `locale/ru.json` and `locale/zh.json` files, the READMEs, `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, `SECURITY-AUDIT.md`, the Client declaration and an absolute-home-path check.

The only runtime file is `cordis.patch.yml`. To use a checkout locally, install its absolute path with **Plugins → Add plugin**; after editing the patch, install the directory again so the profile picks up the new rows. The repository layout:

- `cordis.patch.yml` — the `preset-ux` and `tool-subagent-ux` rows, including the persona text and the preset's plugin list;
- `locale/` — Plugin Manager title and description;
- `icon.svg`, `assets/icon-180.png` — artwork;
- `scripts/verify-bundle.mjs` — the CI check.

## License

MIT © 2026 maxisoft-git
