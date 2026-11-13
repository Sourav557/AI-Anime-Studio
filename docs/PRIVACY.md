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

No product telemetry or analytics endpoint is implemented in this build.
If telemetry is added, it must be opt-in and disclosed.

## User controls

Users can remove local logs, project folders, and cached proxies manually.
A production build should add a documented "Clear local data" action.

## Required before release

- Legal review
- Accurate provider list
- Retention periods
- Support/privacy contact
- Consent flow if telemetry or cloud upload defaults change
