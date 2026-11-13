# Opt-In Diagnostics

## Behavior

```text
Default: disabled
Storage: %USERPROFILE%\.anime_ai_studio\telemetry.json
Network: none
```

Recorded counters:

```text
app_start
export_success
export_failure
export_cancelled
crash
```

Bounded event list:

```text
Last 100 events with timestamp and short event name
```

Not recorded:

```text
Media content
Project names or paths
API keys
Prompts or narration
IP addresses
```

## User control

```text
Settings > Privacy and diagnostics > Enable anonymous local diagnostics
```

The same panel opens the diagnostics folder.

## Support bundle

```powershell
powershell -ExecutionPolicy Bypass -File packaging\collect_support_bundle.ps1
```

Output:

```text
dist\support_bundle.zip
```

Contains logs, telemetry snapshot, OS string and commit. It does not include
media or project files.

## Remaining work

```text
Consent flow on first run
Retention policy
Opt-in upload endpoint (if ever added)
Privacy review
```
