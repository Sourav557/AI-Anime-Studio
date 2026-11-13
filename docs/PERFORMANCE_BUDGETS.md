# Performance Budgets

## Current test gate

```text
tests/test_editor_performance.py
```

| Budget | Threshold | Current local evidence |
|---|---:|---|
| 500-clip editor startup | < 3.0 s | passed |
| 500-clip visible thumbnail widgets | < 120 | passed |
| 500-clip canvas grab | < 1.0 s | passed |
| 1000-clip save + load round-trip | < 2.0 s | 0.187 s measured |
| Golden-frame color render | exact center-color checks | passed |

## Product targets

These are release targets, not all currently enforced by tests.

```text
Cold start                              < 8 s
1080p proxy playback                    >= 30 fps
4K proxy playback                       >= 24 fps
Timeline UI stall                       < 16 ms
Seek latency                            < 120 ms
Autosave recovery                       < 5 s
Successful exports                      > 99%
Crash-free sessions                     > 99.5%
```

## Playback instrumentation

The Program Monitor shows:

```text
Fit | drops N
```

A tick is counted as dropped when it arrives later than 1.8 frame intervals.

## Missing instrumentation

```text
Export success/failure telemetry
Crash-free session telemetry
Startup timing histogram
Long-chapter memory usage
Hardware encoder success rates
```

Telemetry must remain opt-in and must not collect media content or project names.
