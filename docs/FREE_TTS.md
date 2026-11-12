# Free and local TTS engines

## Edge TTS

No key, no GPU, 300+ voices.

```text
Voice Studio → Import all Edge voices
```

Edge is suitable for previews and drafts. Check Microsoft's terms before using it
as the final commercial narration engine.

## Kokoro-82M

Apache-2.0 model, ~50 voices, runs on CPU.

```powershell
venv\Scripts\pip install kokoro soundfile
```

Then restart the app. Provider: `Kokoro`.

## Piper

MIT engine, many community voices, CPU only.

```powershell
venv\Scripts\pip install piper-tts
```

Download an `.onnx` voice plus its `.onnx.json` config into `models/piper/`.

```text
Settings → Voice → Piper voice model
```

Provider: `Piper`.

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

MIT, lightweight multilingual.

```powershell
venv\Scripts\pip install melotts
```

Provider: `MeloTTS`.

## Commercial-use warning

- Kokoro model: Apache 2.0
- Piper code: MIT; individual voice licences can differ
- MeloTTS: MIT
- Qwen3-TTS: Apache 2.0
- Coqui XTTS v2: non-commercial CPML — do not use in a commercial product
- Edge: check Microsoft terms
