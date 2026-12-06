# Performance

## 1000 image clips

```text
Timeline.from_project:  0.064 s
view construction:      0.453 s
first frame:            0.417 s
open total:             0.934 s
working set:            105.6 MB
targets:                2.0 s / 2048 MB
```

**PASS**

## 100 video clips

```text
Timeline.from_project:  0.001 s
view construction:      0.207 s
first frame:            0.045 s
open total:             0.254 s
working set:            78.9 MB
```

**PASS**

## Media cold cache

```text
20 cold thumbnails:     2.295 s
average cold thumbnail: 0.115 s
20 warm thumbnails:     0.001 s
real video decode:      0.066 s
decode target:          0.150 s
```

**PASS** for decode.

## Installed startup

```text
exe cold first run:     14.842 s
exe warm run:           3.363 s
  imports:              1.488 s
  window construction:  1.606 s
  first show:           0.145 s
project-open target:    2.000 s (different metric)
```

Startup improved from 5.704 s to 3.340 s after lazy provider imports and deferring the
Voice page. It is still above 2 s; this is app launch, not project-open.

## Not measured

```text
1000 real video clips
long-session memory growth
cold-cache 1000-clip thumbnails
```

## Commands

```powershell
venv\Scripts\python.exe tools\benchmark_1000.py 1000 image
venv\Scripts\python.exe tools\benchmark_1000.py 100 video
venv\Scripts\python.exe tools\benchmark_media.py
venv\Scripts\python.exe tools\benchmark_startup.py
```

