# CI and Testing

## Editor CI

Workflow:

```text
.github/workflows/editor-ci.yml
```

Runs on Windows:

```text
Python 3.12
FFmpeg installed through Chocolatey
Pinned editor/build dependencies
Editor model/render/golden/shell/crash tests
PyInstaller core build
Artifact upload with SHA256
```

## Clean build script

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_editor_clean.ps1
```

It creates a separate `.venv-build`, installs `requirements-build.txt`, runs the
editor gate, builds the core executable, and writes a SHA256 beside the artifact.

The script assumes a non-Conda Python 3.12 launcher (`py -3.12` by default).

## Golden-frame test

```text
tests/test_editor_golden.py
```

Renders a generated red/blue image, extracts a frame, and checks that the center
color survives scaling and encoding. This catches broken color/filter pipelines
that unit tests would miss.

## Performance gate

```text
tests/test_editor_performance.py
```

Budgets and measured values are documented in:

[PERFORMANCE_BUDGETS.md](PERFORMANCE_BUDGETS.md)

## Current local evidence

```text
CI-equivalent suite: 32 passed
Golden-frame test:    1 passed
Performance tests:    2 passed
PowerShell syntax:    valid
CI YAML:              valid
```

## Not yet verified

```text
GitHub-hosted CI execution
Clean Windows VM
Full AI-pack build
Hardware encoder matrix
Performance budget on 4K media
```
