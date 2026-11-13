# Product Comparison and Gap Plan

Compared against CapCut Desktop, Wondershare Filmora, and Kdenlive.
This is a product-engineering comparison, not a claim of feature parity.

## Feature matrix

| Capability | CapCut Desktop | Filmora | Kdenlive | Anime AI Studio |
|---|---|---|---|---|
| Multi-track timeline | Yes | Yes | Yes | Yes, 4 semantic tracks |
| Clip thumbnails | Yes | Yes | Yes | Yes, virtualized |
| Track resize/reorder | Partial | Yes | Yes | Yes, Video/Overlay |
| Multi-select group move | Yes | Yes | Yes | Yes |
| Snapping | Yes | Yes | Yes | Yes |
| Context menus | Yes | Yes | Yes | Yes |
| Inline rename | Yes | Yes | Yes | Yes |
| Transition handles | Yes | Yes | Yes | Yes, duration |
| Keyframe curves | Yes | Yes | Yes | Yes, volume/opacity/position/scale |
| Timeline markers | Yes | Yes | Yes | Yes, added in this phase |
| Autosave/recovery | Yes | Yes | Yes | Yes |
| Proxy media | Yes | Yes | Yes | Yes |
| Composite preview | Yes | Yes | Yes | Yes, low-res proxy |
| Transform/color controls | Yes | Yes | Yes | Yes, color balance and wheels |
| Blend modes | Yes | Yes | Yes | Yes, full-frame overlay blends |
| Speed/retime | Yes | Yes | Yes | Yes, baked speed ramps |
| Audio ducking | Partial | Yes | Yes | Yes, per-clip depth and overlap envelope |
| Safe-area guides | Yes | Yes | Yes | Yes |
| JKL transport | Yes | Yes | Yes | Yes, reverse/stop/forward with 2×/4× |
| Motion tracking | Yes | Yes | Yes | Template tracking to position keyframes |
| Multicam | No | Partial | Yes | Basic angle switching per clip |
| Scopes | No | Partial | Yes | Live RGB/luma histograms |
| Color wheels | Yes | Yes | Yes | Yes |
| Collaboration/cloud | Yes | Partial | No | No |
| Signed installer | Yes | Yes | Yes | Self-signed Setup.exe |
| Optional AI pack | Yes | Partial | No | Core build excludes it |

## Sources used for comparison

- CapCut desktop editing workflow and marker/shortcut coverage:
  https://www.devdoido.com.br/p/capcut-editing-hacks-for-desktop-10-verified-tips/
- Filmora user guide, markers and editing tools:
  https://filmora.wondershare.com/guide/filmora-12-user-guide-for-mac.pdf
- Desktop editor comparison context:
  https://unstore.io/discover/best-capcut-alternatives-desktop/

## Priority order

### P0 — Distribution credibility

1. Signed executable and installer
2. Stable full-studio build or clearly separated AI pack
3. Full-repository regression suite on a clean machine

### P1 — Editor depth

1. Motion tracking
2. Synchronized multicam instead of per-clip angle switching
3. Continuous playback engine
4. Resumable exports and render cache

### P2 — Professional workflow

1. Color management and LUTs
2. Audio buses and loudness normalization
3. Collaboration/cloud review
4. Clean-machine release QA and public signing

## Implemented from this comparison

- Timeline markers with color flags, persistence, context-menu add/delete, and `M` shortcut
- Speed/retime from 0.25× to 4× with render and preview support
- Speed-ramp curve baked into independent timeline segments
- Three-way color balance for shadows, midtones, and highlights
- Draggable shadows/midtones/highlights color wheels
- Live RGB and luma histogram scopes on the Program Monitor
- Audio ducking under overlapping audio, with adjustable depth
- Freeze Frame at Playhead, captured from the selected visual clip
- Screen/multiply/add/overlay/softlight/difference/darken/lighten blends
- Title-safe/action-safe monitor overlay
- J/K/L shuttle transport: reverse, stop, forward, 2× and 4×
- Virtualized clip/thumbnail painting for long chapters
- Rich media cards, transform/color inspector, composite preview
- Per-user installer/uninstaller and bundled FFmpeg
- 3D LUT import (`.cube`/`.3dl`) with project-local copies
- Dynamic loudness normalization on export
- Template motion tracking to overlay position keyframes
- Compiled Inno Setup installer, signed with a local development certificate

## Honest position

Anime AI Studio is now a capable advanced editor and a launchable core package.
It is **not** at CapCut/Filmora parity and is **not** commercially signed or
fully QA-qualified. The next editor phase should add blend modes, retiming,
ducking, and safe-area overlays before claiming parity with mature editors.
