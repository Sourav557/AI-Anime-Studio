# Anime AI Studio: Project Instructions

## Product
A commercial Windows/macOS/Linux desktop app (Python 3.11 + PySide6) that turns
source material into narrated videos using AI:
1. Anime recap/explainer videos from video files (scene detect, transcribe, AI script, TTS, render)
2. Webtoon/manga/comic recap videos from chapter images (panel slicing, vision analysis, script, TTS, pan/zoom render)
3. Multiple vertical Shorts (9:16) cut from a finished project, with animated captions
4. Thumbnail generator (best-frame selection, subject cutout, template composition)
5. SEO metadata (titles, descriptions, tags)

## WORKING RULES (most important section)
- Work on ONE task at a time. Do not start the next task until I say so.
- After writing code, RUN it and show me the real terminal output.
- Never say something "works" unless you ran it and saw it work.
- Every module in core/ gets a command-line entry point and a pytest test.
- Do NOT build any UI until I explicitly say "start UI phase".
- Do not invent mock data or fake fallback results. If a library, binary, or API
  call fails, raise a clear exception with an actionable message.
- Low-level code raises. Exceptions are caught ONLY at boundaries (CLI main,
  worker threads) where they are logged and reported to the user.
- Commit to git after every working step with a clear message.
- If something is ambiguous, ask me one short question before coding.
- Keep functions small and typed. No dead code, no unused files.

## Tech decisions (do not change without asking)
- Python 3.11, PySide6 (NOT PyQt6; license reasons).
- Call FFmpeg/ffprobe through a small wrapper (`core/ffmpeg_utils.py`) that uses
  `subprocess` with argument LISTS (never shell=True), parses `-progress` output
  for progress callbacks, supports cancellation, and returns stderr in errors.
  Do not use ffmpeg-python.
- Scene detection: PySceneDetect. Transcription: faster-whisper.
- LLM access through a provider-agnostic interface (`core/ai/base.py`) with
  implementations for Anthropic, OpenAI, and Ollama. API keys come from env vars
  or a local settings file, never hard-coded.
- TTS: Edge-TTS as default plus Kokoro or Piper as an offline fallback,
  behind one `TTSEngine` interface.
- Preview playback in the UI (later phase): do not use QMediaPlayer. Use image
  preview + QAudioOutput/QSoundEffect, or libmpv.
- Only use libraries with permissive/LGPL licenses. Keep a `LICENSES.md`
  listing every dependency and its license. Flag any GPL/AGPL/non-commercial one.
- Use `opencv-python-headless`, not `opencv-python`.

## Architecture
```
AnimeAIStudio/
  CLAUDE.md
  requirements.txt
  main.py                  # app entry (UI phase only)
  cli.py                   # headless entry: python cli.py <command> ...
  core/                    # ZERO Qt imports in this folder
    project.py             # Project/Segment dataclasses, JSON save/load, schema version
    cache.py               # hash(input + settings) -> cached result on disk
    jobs.py                # job runner with progress + cancel callbacks
    ffmpeg_utils.py        # probe, cut, concat, run-with-progress
    ingest_video.py        # ffprobe + scene detection -> segments
    ingest_comic.py        # image import + panel slicing
    transcribe.py          # faster-whisper -> segment dialogue + word timings
    ai/
      base.py              # LLMProvider interface (text + vision)
      anthropic_provider.py
      openai_provider.py
      ollama_provider.py
      vision.py            # panel/frame analysis prompts
      script.py            # narration writing with word budgets + story-so-far
      scoring.py           # hook/cliffhanger scoring for shorts
      seo.py               # titles, descriptions, tags
    audio/
      tts_base.py
      tts_edge.py
      tts_kokoro.py
      mixer.py             # ducking via sidechaincompress
    render/
      long_video.py        # anime recap render, comic pan/zoom render
      shorts.py            # 9:16 reframe + captions (ASS)
      captions.py          # word-level ASS generation
    thumbnails/
      candidates.py
      cutout.py
      compose.py
  ui/                      # PySide6 (only after "start UI phase")
  tests/
  samples/                 # small test video + 10 comic pages
  prompts/                 # all LLM prompt templates as text files, versioned
  logs/
```

## Project file format (`project.json`, schema_version 1)
Every feature reads from and writes to this. Never pass ad-hoc data between modules.
```json
{
  "schema_version": 1,
  "name": "series_ep1",
  "source_type": "anime | comic",
  "source_files": ["samples/test.mp4"],
  "settings": {"language": "en", "voice": "en-US-ChristopherNeural", "llm": "anthropic"},
  "cast": [{"name": "Kael", "description": "...", "reference_images": []}],
  "story_so_far": "",
  "segments": [
    {
      "id": 1,
      "visual": {"type": "clip | image", "file": "...", "start": 0.0, "end": 6.2, "crop": null},
      "dialogue": [{"start": 0.4, "end": 2.1, "text": "..."}],
      "analysis": "what happens in this segment",
      "narration": "",
      "word_budget": 18,
      "audio": {"file": null, "duration": null},
      "characters": [],
      "hook_score": null,
      "user_edited": false
    }
  ]
}
```
Rules: saving must be atomic (write temp file then rename). Loading must validate
the schema version. Segments the user edited (`user_edited: true`) are never
overwritten by regeneration unless explicitly requested.

## Quality bar for the narration step
- Narration length per segment must fit a word budget computed from clip duration
  (about 2.5 words per second of speech) and then be verified against the REAL
  TTS audio duration.
- If TTS audio is longer than the clip: first ask the LLM to shorten; then
  slightly slow the clip (max 0.85x), then freeze the last frame. Never speed
  up speech beyond 1.15x.
- Keep a running `story_so_far` so narration stays coherent across the episode.
- Dialogue is converted to reported speech in narration.

## Error handling and logging
- Use the `logging` module, writing to `logs/app.log` plus console.
- Every CLI command exits non-zero with a clear message on failure.
- Long jobs report progress (0-100) via callback and are cancellable.

## Definition of done for any task
1. Code written. 2. Command-line test run with real output shown.
3. pytest passes. 4. Git commit made. 5. You tell me exactly what to try myself.