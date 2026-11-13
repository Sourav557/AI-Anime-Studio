# Anime AI Studio — Privacy Notes

This file is a product-engineering draft, not legal advice.

## Local data

- Project files are stored wherever the user saves them.
- Timeline autosave is stored under the project's `.anime_ai_studio/` folder.
- Logs are written under the repository/user log location.
- API keys are stored in the operating-system credential store where supported.
- Project JSON strips secret values before saving.

## Network processing

When the user selects a cloud provider (Anthropic, OpenAI, Azure, ElevenLabs,
or a custom endpoint), the relevant text, images, or audio may be sent to that
provider. Provider terms and retention policies apply.

## Telemetry

An **opt-in local diagnostics** counter store is implemented at:

```text
%USERPROFILE%\.anime_ai_studio\telemetry.json
```

It records only:

```text
App starts
Export success/failure/cancel
Crash type
```

It does not collect media, project names, API keys, prompts, or upload data.
It is disabled by default and can be toggled in Settings.

## Support bundle

```powershell
powershell -ExecutionPolicy Bypass -File packaging\collect_support_bundle.ps1
```

The bundle includes logs, the local diagnostics snapshot, OS build and commit.
It excludes projects and media.

## User controls

Users can remove local logs, project folders, and cached proxies manually.
A production build should add a documented "Clear local data" action.

## Required before release

- Legal review
- Accurate provider list
- Retention periods
- Support/privacy contact
- Consent flow if telemetry or cloud upload defaults change
