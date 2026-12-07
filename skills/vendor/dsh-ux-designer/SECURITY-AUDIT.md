# Security audit — dsh-ux-designer

**Version audited:** 1.0.0 · **Date:** 2026-11-28 · **Reviewed by:** the read-only
`security-audit` agent preset in DeepSeek Harness.

**Method:** static review of this repository's Host and Client code, manifest, patch and
packaging, followed by the plugin's own smoke tests after every fix. No code was executed
during the audit itself; nothing outside this repository was reviewed: DSH itself,
`node_modules`, and third-party services are out of scope.

## Data flow

The bundle is a patch only: no JavaScript, no network, no shell, no filesystem access of its own.
It declares an agent preset and one delegation tool, so every capability belongs to the DSH
packages the preset mounts. Every outbound request is made by those packages under their own
rules.


## Findings and fixes

| id | severity | problem | fix |
|---|---|---|---|
| UX-1 | medium | The `ux` preset granted a shell (`tool-bash`/`tool-pwsh`) to an agent whose job is to open pages it did not write — the standard prompt-injection → command-execution chain. | The shell rows are removed. The preset keeps file write (it must produce screens) and the preview/measure tools. |
| UX-2 | low | `subagent_ux` could delegate to the `design` preset owned by another bundle, whose surface was not reviewed here. | `allowedAgentPresets` lists only this bundle's `ux` preset. |
| UX-3 | low | `!!js` in the patch executes JavaScript at config load to locate the bundled skills. | Kept (the file is trusted, it ships in this package and takes no external input) and documented as trusted code in the patch comments. |

## Verified guarantees

- Patch-only bundle: `package.json` declares `dsh.bundle.patch` and nothing else — no `main`, no `exports`, no client half, no dependencies, no install scripts.
- The persona is inert text: it grants no capability and stops after at most three measure-and-fix rounds.
- `tool-fs` is mounted with `applyPatch: false`.

## Residual risk

A delegated child receives the preset's tool set, not the caller's restrictions — a team member
who is limited in the parent session is not automatically limited in the child. A preset cannot
structurally remove tools that other plugins register at host level; it can only instruct against
them. Agent instructions are not a security boundary.
