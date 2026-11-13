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

## SBOM

See [SBOM.md](SBOM.md).

## Performance gate

```text
tests/test_editor_performance.py
```

Budgets and measured values are documented in:

[PERFORMANCE_BUDGETS.md](PERFORMANCE_BUDGETS.md)

## Clean-environment result

A fresh non-Conda Python 3.11 environment was created with `uv`:

```text
.venv-clean
```

Hash-pinned locks:

```text
requirements-editor.lock
requirements-build.lock
```

Verified with:

```text
uv pip install --dry-run --require-hashes
Checked 25 packages
Would make no changes
```

The editor-only gate passed:

```text
20 passed
```

The core executable also built successfully from that environment, was signed,
installed, and launched.

Shell tests require the full AI app dependencies; they are in a separate CI job.

## Current local evidence

```text
Editor gate:          20 passed in clean venv
Local full gate:      32 passed
Core clean build:     succeeded
Signed Setup install: succeeded
Launch smoke test:    responsive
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
