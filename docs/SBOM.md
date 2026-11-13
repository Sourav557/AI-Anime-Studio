# Software Bill of Materials (Editor)

This is a human-readable SBOM for the core editor. The authoritative hashes are
in:

```text
requirements-editor.lock
requirements-build.lock
```

## Runtime components

| Component | Version | Purpose | License |
|---|---|---|---|
| Python | 3.11 / 3.12 supported | Runtime | PSF |
| PySide6 | 6.8.1 | Qt UI | LGPLv3 / commercial |
| shiboken6 | 6.8.1 | Qt bindings | LGPLv3 / commercial |
| keyring | 25.5.0 | OS credential storage | MIT |
| Pillow | 11.0.0 | Image handling/tests | HPND |
| FFmpeg | bundled/current build | Decode/encode | Build-dependent GPL/LGPL |

## Build/test components

| Component | Version | Purpose | License |
|---|---|---|---|
| PyInstaller | 6.22.3 | Packaging | GPL-2.0 with bootloader exception |
| pytest | 8.3.4 | Test runner | MIT |
| altgraph | 0.17.5 | PyInstaller dependency | MIT |
| pefile | 2024.8.26 | PE parsing | MIT |
| pywin32-ctypes | 0.2.3 | Windows integration | BSD-3-Clause |
| setuptools | 84.2.1 | Build support | MIT |

## Full studio (not in core package)

The full AI stack adds faster-whisper, CTranslate2, OpenCV, PySceneDetect,
provider SDKs and TTS engines. Those are intentionally excluded from the core
installer and still require a separate AI-pack build and license audit.

## Release actions

```text
Ship requirements-editor.lock / requirements-build.lock
Include Qt LGPL notices and relinking information
Decide FFmpeg build and redistribute its license/source offer
Audit AI-pack model and voice licenses before shipping
```

This document is engineering metadata, not legal advice.
