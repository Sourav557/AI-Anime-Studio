# Anime AI Studio — Dependency License Audit

This is an engineering audit aid, not legal advice. Verify every entry against
the exact installed package version and the license shipped with the wheel.

| Dependency | Declared license | Release action |
|---|---|---|
| PySide6 / Qt 6 | LGPLv3 or commercial | LGPL obligations or commercial Qt license |
| FFmpeg / ffprobe | Build-dependent (GPL/LGPL) | Choose and bundle a compliant build + notices |
| PySceneDetect | BSD-3-Clause | Include notice |
| faster-whisper | MIT | Include notice |
| CTranslate2 | MIT | Include notice |
| edge-tts | Verify installed package metadata | Include notice / confirm redistribution |
| opencv-python-headless | Apache-2.0 | Include notice |
| NumPy | BSD-3-Clause | Include notice |
| Pillow | HPND | Include notice |
| requests | Apache-2.0 | Include notice |
| Anthropic SDK | MIT | Include notice |
| OpenAI SDK | Apache-2.0 | Include notice |
| Ollama SDK | MIT | Include notice |
| keyring | MIT | Include notice |
| pypdfium2 | Verify installed package metadata | Include notice |
| srt | MIT | Include notice |
| pytest | MIT | Development only |
| Kokoro ONNX | Verify model and package licenses | Model redistribution audit |
| Piper | Verify binary/model licenses | Binary/model redistribution audit |

## PySide6 / Qt

If distributing under LGPLv3:

- Keep Qt dynamically linked.
- Include the LGPL text and Qt copyright notices.
- Provide the means to replace the Qt libraries.
- Do not statically link Qt without a commercial license.

## FFmpeg

FFmpeg licensing depends on the build configuration. A GPL build changes the
distribution obligations for the combined product. Decide the FFmpeg build
before selling and ship the corresponding license/source offer.

## Models and voices

Voice models, ONNX models, and downloaded provider voices may have separate
terms. Audit them independently from the Python dependencies.
