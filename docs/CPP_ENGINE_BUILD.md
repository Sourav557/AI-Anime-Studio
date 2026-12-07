# C++ Engine Build (Windows, no Visual Studio)

The engine can be built with the Zig-bundled Clang toolchain:

```powershell
venv\Scripts\python.exe -m pip install cmake ninja ziglang
venv\Scripts\python.exe -m cmake -S engine -B engine\build_zig2 -G Ninja `
  -DCMAKE_MAKE_PROGRAM="E:/Anime AI Studio 1/venv/Scripts/ninja.exe" `
  -DCMAKE_CXX_COMPILER="E:/Anime AI Studio 1/tools/zig-cxx.cmd" `
  "-DCMAKE_AR:FILEPATH=E:/Anime AI Studio 1/tools/zig-ar.cmd" `
  "-DCMAKE_RANLIB:FILEPATH=E:/Anime AI Studio 1/tools/zig-ranlib.cmd"
venv\Scripts\python.exe -m cmake --build engine\build_zig2 --parallel 4
```

## Verified checks

```text
timeline_test.exe              5 passed
timeline_compositor_test.exe   5 passed
audio_test.exe                 4 passed
```

The compositor now honors:

```text
track order (lower tracks first)
clip x / y
clip opacity
caption text
evidence-free empty background
```

## Scope

This verifies the CPU compositor and timeline. It does not claim a complete GPU
renderer, D3D12/Vulkan/Metal backend, or a full C++ replacement of every Python
timeline command.
