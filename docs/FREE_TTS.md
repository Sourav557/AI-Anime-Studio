# Free and local TTS engines

## Edge TTS

No key, no GPU, 300+ voices.

```text
Voice Studio → Import all Edge voices
```

Edge is suitable for previews and drafts. Check Microsoft's terms before using it
as the final commercial narration engine.

## Kokoro-82M

Apache-2.0 model, ~50 voices, runs on CPU. This installation uses the
torch-free ONNX runtime.

```powershell
venv\Scripts\pip install kokoro-onnx espeakng-loader phonemizer
```

Download:

```text
https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx
https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin
```

Place both in `models/kokoro/`.

Verified locally with `af_heart`: 2.92 s of audio.

## Piper

MIT engine, many community voices, CPU only.

Preferred installation on Windows: the standalone binary.

```text
https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip
```

Extract so the executable is:

```text
tools/piper/piper/piper.exe
```

Download a voice and its config:

```text
https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json
```

Place both in `models/piper/`.

Verified locally with `en_US-lessac-medium`: 2.73 s of audio.

## Qwen3-TTS 0.6B

Apache-2.0, local cloning and custom voices. On a 4 GB GPU use the 0.6B model;
the 1.7B VoiceDesign model needs roughly 5–6 GB VRAM.

Run an OpenAI-compatible local server and set:

```text
QWEN_TTS_URL=http://127.0.0.1:8002
```

or:

```text
Settings → Voice → Qwen3-TTS local server URL
```

Provider: `Qwen3`.

The adapter expects:

```text
POST /v1/audio/speech
{"model":"qwen3-tts-0.6b","input":"...","voice":"Aiden","response_format":"wav"}
```

## MeloTTS

MIT, lightweight multilingual — **not compatible with this Python 3.12 app
environment**. Upstream requires `torch<2.0` and dependencies that do not build
here. Use Kokoro or Piper for local voices.

Provider remains visible only under **Show unavailable providers** and cannot
synthesize until a compatible Python 3.10/3.11 environment is provided.

## Commercial-use warning

- Kokoro model: Apache 2.0
- Piper code: MIT; individual voice licences can differ
- MeloTTS: MIT
- Qwen3-TTS: Apache 2.0
- Coqui XTTS v2: non-commercial CPML — do not use in a commercial product
- Edge: check Microsoft terms
