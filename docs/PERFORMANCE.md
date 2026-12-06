# Performance

## 1000 image clips

```text
Timeline.from_project:  0.064 s
view construction:      0.453 s
first frame:            0.417 s
open total:             0.934 s
working set:            105.6 MB
target:                 2.0 s / 2048 MB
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

## Not measured

```text
installed-exe cold start
real decoded frame (the first-frame metric includes UI paint only)
thumbnail warm/cold cache
long-session memory growth
```

## Commands

```powershell
venv\Scripts\python.exe tools\benchmark_1000.py 1000 image
venv\Scripts\python.exe tools\benchmark_1000.py 100 video
```
