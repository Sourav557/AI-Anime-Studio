# AI-Native Engine Vision

## 0. Purpose

Build an editor that is not "a video editor with AI buttons" but an **AI-native
production system**:

```text
every frame, word, speaker, shot and edit decision is a first-class,
addressable, versioned object that humans and agents can query and modify
with evidence.
```

The target is not to clone CapCut or Filmora. The target is to make timeline editing,
narration, translation, dubbing, reframing, search and generation operate on one
semantic model with deterministic, reversible operations.

## 1. Product Thesis

```text
Traditional NLE:
  media files + tracks + clips + effects + render

AI-native editor:
  semantic scene graph
  + evidence-linked transcript/diarization/vision
  + editable generation graph
  + agent operations with undo and provenance
  + deterministic render graph
```

The moat is not a model. Models are rented and replaced. The moat is:

```text
1. the semantic project graph
2. the evidence corpus for each project
3. reversible AI edit operations
4. real-time engine performance
5. local/private execution
6. provenance and rights enforcement
```

## 2. System Layers

```text
L6  Collaboration / review / publishing
L5  Agent orchestration and creative workflows
L4  Semantic understanding and generation services
L3  Timeline, audio, compositor, render graph
L2  Media cache, proxy, decode/encode, GPU, model runtime
L1  OS: Windows/macOS/Linux, NPU/GPU, storage, network
```

### L1 — Hardware abstraction

```text
CPU:     x86_64 + ARM64
GPU:     D3D12 / Vulkan / Metal
NPU:     DirectML, CoreML, QNN, OpenVINO
Audio:   WASAPI / CoreAudio / PipeWire
Storage: local SSD, NAS, object storage
```

### L2 — Runtime

```text
decode pool        FFmpeg libav, hardware decode
encode             NVENC/QSV/AMF/VideoToolbox + software
frame pool         zero-copy GPU textures
model runtime      ONNX Runtime + TensorRT/DirectML/CoreML
audio engine       float32 mixer, WASAPI
cache              SQLite + content-addressed disk store
proxy              per-source, per-quality, resumable
```

### L3 — Editing engine

```text
TimelineModel      immutable snapshots, persistent IDs
CommandStack       transactions, undo/redo, coalescing
Compositor         GPU graph, colorspace-correct
AudioMixer         sample-accurate, ducking, buses
PlaybackClock      one clock, audio-master
RenderGraph        preview/export parity
```

### L4 — Semantic layer

```text
Transcript         word-level, speaker-attributed
Vision index       shot, character, action, emotion, object
Scene graph        entities, relationships, continuity
Embeddings         text/image/audio vectors per object
Generation graph   prompts, seeds, model versions, outputs
Evidence           every AI claim links to source time range
```

### L5 — Agents

```text
Director agent     structure, pacing, hook, cliffhanger
Script agent       narration with word budgets and continuity
Editor agent       rough cut, B-roll, reframing
Audio agent        voice casting, dubbing, mixing
QA agent           continuity, caption, sync, rights checks
```

Agents do not edit pixels directly. They emit typed edit operations into the
CommandStack, which can be previewed, rejected, undone and audited.

### L6 — Collaboration

```text
review links, comments, approvals
versioned project history
render farm / distributed encode
publishing presets
```

## 3. Semantic Project Graph

Replace a flat `segments` list as the only model with a graph:

```text
Project
  Sequence[]
    Track[]
      Clip[]
        SourceRange
        Transform
        Effects[]
        AudioBus
        Captions[]
        Provenance
  Entity[]        characters, locations, props
  Shot[]          visual units
  Beat[]          story units
  Asset[]         media, voices, music, SFX
  Generation[]    model, prompt, seed, output, license
```

Every object has:

```text
id
version
parent
created_by (human/agent/model)
evidence (source ranges, confidence)
license / consent
created_at / modified_at
```

### Why this matters

```text
“Find every shot where the hero is alone and rain is visible”
“Replace all narration in scene 4 with a calmer voice”
“Translate captions to Japanese and keep timing”
“Undo the AI reframing but keep the cut”
```

These are graph queries plus typed operations, not prompt roulette.

## 4. Edit Operation Protocol

All changes are typed commands:

```text
trim_clip(clip_id, in, out)
move_clip(clip_id, track, time)
set_speed(clip_id, rate)
replace_narration(segment_id, voice_id, text)
reframe(shot_id, target_aspect, subject_id)
translate_captions(sequence_id, language)
generate_broll(beat_id, prompt, duration)
```

Each command returns:

```text
patch
affected objects
preview frame(s)
cost estimate
confidence
reversible inverse
```

No agent writes project JSON directly. This is how we keep AI powerful without making
the project unstable.

## 5. AI Capability Roadmap

### Vision

```text
shot detection, scene segmentation
character re-identification
action/emotion recognition
object tracking and segmentation
depth estimation
aesthetic scoring
continuity checking
```

### Language

```text
transcription + diarization
story understanding
narration with word budgets
hook/cliffhanger scoring
translation with timing constraints
SEO metadata
```

### Audio

```text
voice cloning with consent
multilingual dubbing
lip sync
music generation
SFX generation
stem separation
loudness and ducking
```

### Video generation

```text
B-roll generation
inpainting / object removal
outpainting / reframing
frame interpolation
upscaling
style transfer
```

### Agentic workflows

```text
“Make a 60-second recap from this chapter”
“Find the strongest hook and cut three shorts”
“Dub this episode in Hindi with the same narrator”
“Fix all caption overflows and continuity errors”
```

Every workflow is a plan of typed operations with cost and preview.

## 6. Model Runtime Strategy

```text
Local first:
  small/medium models on NPU/GPU
  private projects never leave the machine

Cloud when needed:
  large generation models
  batch rendering
  translation/dubbing

Routing:
  task → quality/latency/cost policy
  explicit user consent for upload
  content hash cache to avoid repeat spend
```

### Model registry

```text
model_id, version, license, size, hardware, task, quality, cost
```

A project records the exact model version used for every generation. Reproducibility
requires it.

## 7. Real-Time Performance Targets

```text
Project open, 1000 clips             < 2 s
First frame                          < 150 ms
Seek to frame                        < 100 ms
Preview 1080x1920                   30/60 fps
Audio round trip                    < 20 ms
Edit latency                         < 16 ms
Timeline pan/zoom                    60 fps
Proxy generation                    background, resumable
Memory, 1000 clips                  < 2 GB
Crash recovery                      < 5 s
```

## 8. Reliability Model

```text
UI process never decodes or mixes
Engine service owns media and playback
Crash in engine → UI survives, recovery journal restores
Crash in UI → engine flushes and exits cleanly
Every long job: progress, cancel, resume, timeout
Every AI operation: preview, cost, undo, audit
```

### Deterministic test harness

```text
synthetic project generator (10/100/1000 clips)
headless playback with captured audio samples
golden-frame render comparison
installed-build smoke test with exact hash
fault injection: kill engine, unplug media, fill disk
```

## 9. Safety, Rights and Trust

```text
C2PA / content credentials
visible + invisible AI disclosure where required
voice consent record per speaker
training-data and asset license records
watermarking for generated media where required
local-only mode
no hidden uploads
```

This is a product moat, not paperwork. Studios cannot adopt an editor without it.

## 10. Plugin and Extensibility Model

```text
C++ engine ABI for performance plugins
WASM sandbox for community effects
Python worker API for AI models
Declarative effect graph for simple plugins
```

Plugin manifest:

```text
id, version, license, permissions, hardware, input/output schema
```

## 11. Team Shape

Minimum credible team:

```text
1 engine architect (C++/GPU)
1 audio engine engineer
1 media/codec engineer
1 AI platform engineer
1 senior Qt/UI engineer
1 QA/automation engineer
1 product/design
```

Solo path is possible but slower; the plan must not pretend otherwise.

## 12. Phased Roadmap

### Phase A — Stabilize and instrument (weeks 1–4)

```text
build hash in UI
installed smoke test
synthetic project generator
remove Qt/mpv audio from editing path
```

### Phase B — Native editing core (months 2–4)

```text
C++ timeline model
command stack
GPU compositor
WASAPI mixer
decode pool
```

### Phase C — AI semantic layer (months 4–6)

```text
transcript/vision index
scene graph
typed AI operations
model registry
```

### Phase D — Agent workflows (months 6–8)

```text
director/script/editor/audio agents
preview + undo + cost
batch shorts/thumbnails/SEO
```

### Phase E — Collaboration and scale (months 8–12)

```text
review, versioning, distributed render
plugin SDK
local/cloud model routing
```

### Phase F — Ahead-of-market capabilities (year 2)

```text
real-time multilingual dubbing
semantic search across episodes
continuity-aware generation
agent-directed rough cuts
on-device NPU pipeline
```

## 13. KPIs

```text
crash-free sessions
time to first frame
playback dropped frames
audio sync error
edit latency p95
AI operation acceptance rate
cost per finished minute
render success rate
recovery success rate
```

## 14. What Not to Do

```text
Do not chase every model release
Do not put agents directly on the filesystem
Do not hide AI cost or uploads
Do not use one giant timeline for a 34-minute episode
Do not call a fallback chain an engine
Do not claim “flawless” without installed evidence
```

## 15. First 90 Days

### Days 1–14

```text
version stamp + installed smoke test
synthetic 100/1000-clip projects
remove QSoundEffect/QAudioSink/winsound from playback
```

### Days 15–45

```text
C++ TimelineModel + CommandStack
WASAPI AudioMixer
play narration from installed app
```

### Days 46–75

```text
GPU compositor
decode pool
proxy/cache service
```

### Days 76–90

```text
semantic index v1
typed operations: trim, move, replace narration, reframe
agent rough-cut prototype
```

## 16. Definition of “Superpowerful”

Not “more AI buttons.” It means:

```text
a user can describe a finished video
the system proposes a typed plan
every step is previewable, reversible and costed
the engine plays it in real time
the result is reproducible and rights-auditable
```

That is the system worth building.

## 16. Implementation Status (repository)

```text
DONE
  installed Windows smoke test
  C++ timeline, CPU compositor and D3D11 GPU readback built and tested
  unified director/script/editor/audio agent suite
  NPU/GPU execution-provider discovery wired into ONNX sessions
  certificate-backed C2PA signing (official c2pa-python)
  native D3D11 preview + WASAPI mixer
  semantic index with evidence and relation edges
  typed AI operations and agent plans
  review, versions, comments
  WASM plugin runtime, signing, effects, presets
  distributed render: TLS, retries, resumable/checksummed upload, audit
  cross-episode search
  Ed25519 provenance and plugin signing
  model routing policy + hardware/NPU provider discovery
  multilingual dubbing track pipeline
  continuity-aware narration with spoiler rejection
  local KPI computation + crash telemetry
  real-video 1000-clip soak harness
  macOS/Linux PyInstaller spec + CI matrix
```

```text
PARTIAL
  C++ compositor: CPU path/track ordering/opacity verified; full GPU
    D3D12/Vulkan/Metal backend is not complete
  NPU: provider selection only; no NPU model benchmarked
  agent suite: unified facade exists; production agent quality is not proven
  cross-platform: builds are defined but not run on macOS/Linux here
  1000 real videos: harness exists; no 1000-file real library supplied
  KPIs: local counters, no dashboard or upload
```

```text
BLOCKED (external)
  C2PA trusted certificate and trust chain; signing works with a supplied cert,
  the test cert is self-signed and not trusted
  real ElevenLabs clone test (API key + consent evidence)
  macOS/Linux/ARM64 runtime verification
  team, legal, rights and support structure
```
