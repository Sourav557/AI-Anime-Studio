# Support

## Before contacting support

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\release_gate.ps1
```

Collect:

```text
Application version and commit
Windows version
Release gate report: dist/release/release_gate.json
The project's crash report, if present
A support bundle, after reviewing it for project names and secrets
```

## Support scope during trusted beta

```text
Installation and launch failures
Project load and recovery failures
Export failures with FFmpeg stderr
Preset sync conflicts
Reproducible editor crashes
```

Not supported during beta:

```text
General video-editing training
Third-party AI provider billing or outages
Custom feature development
macOS/Linux installation
```

## Contact

```text
[SUPPORT EMAIL]
[SUPPORT HOURS / TIME ZONE]
[RESPONSE TARGET]
```

## Status

This is a trusted-beta support template. It must be replaced with a real owner,
channel and response commitment before a paid public release.
