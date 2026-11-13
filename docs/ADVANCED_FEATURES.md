# Advanced Editor Features

## Continuous preview decoder

Forward playback starts an FFmpeg rawvideo stream for the active Video clip.

```text
Preview size: up to 360x640
Rate: 30 fps source cadence
Audio: previewed separately with QSoundEffect
Boundary: restarts at the next clip
Fallback: proxy/prefetch path if the stream fails
```

Limitations:

```text
Audio master clock uses QAudioSink.processedUSecs() when an audio device is
available; otherwise the elapsed timer/QSoundEffect fallback is used
Image overlays and caption text are painted onto streamed frames
Reverse playback uses FFmpeg `reverse` for up to 15 seconds
```

Audio clock falls back silently when no output device is present, so headless
tests cannot prove real-device synchronization.

## Synchronized multicam

`Angle cut` in the inspector cuts the selected clip at the playhead and assigns
the chosen camera from that point forward. Every angle uses the same clip
in-point, so cuts remain time-aligned.

Limitations:

```text
Automatic waveform cross-correlation via Sync
Per-angle offsets stored in angle_offsets
Render/preview advance each angle by its offset
```

## LUT color management

```text
Load LUT... accepts .cube/.3dl
Copies the LUT into .anime_ai_studio/luts
Render uses FFmpeg lut3d with tetrahedral interpolation
Clear LUT removes the effect
```

## Audio buses and loudness

```text
Bus: Dialogue / Music / Effects per audio clip
Settings: per-bus gain (0-2x)
Export: dynamic loudness normalization
```

Limitations:

```text
Two-pass EBU R128 loudnorm measurement on the mixed audio
Silent material falls back to dynaudnorm plus alimiter true-peak limiting
No sidechain per bus; existing per-clip ducking remains
```

## Motion tracking

```text
Tools: Track Point...
Click a point in the Program Monitor
OpenCV template matching generates overlay position keyframes
```

OpenCV is now bundled in the core package.

## Verification

```text
Full editor suite: 48 passed
Release verifier: 7 checks passed
Installed app: launched
```
