# Performance

## 1000-clip timeline benchmark

```text
clips:                  1000
Timeline.from_project:  0.061 s
view construction:      0.947 s
first frame:            0.725 s
open total:             1.733 s
target:                 2.0 s
```

Result: **PASS** for synthetic 1000 image clips under Qt offscreen.

Not measured:

```text
memory usage
real video decode/first frame
thumbnail network/disk warm-up
installed-build startup
```

Run:

```powershell
venv\Scripts\python.exe tools\benchmark_1000.py 1000
```
