# Full studio build with AI/transcription modules and a lean dependency graph.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = Path(SPECPATH).resolve().parent
_wasm_datas, _wasm_binaries, _wasm_hidden = collect_all("wasmtime")
_crypto_datas, _crypto_binaries, _crypto_hidden = collect_all("cryptography")
_c2pa_datas, _c2pa_binaries, _c2pa_hidden = collect_all("c2pa")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=list(_wasm_binaries) + list(_crypto_binaries) + list(_c2pa_binaries),
    datas=([(str(ROOT / "prompts"), "prompts")] if (ROOT / "prompts").exists() else []) + collect_data_files("kokoro_onnx") + _wasm_datas + _crypto_datas + _c2pa_datas + ([(str(ROOT / "models"), "models")] if (ROOT / "models").exists() else []) + ([(str(ROOT / "assets"), "assets")] if (ROOT / "assets").exists() else []) + ([(str(ROOT / "ui" / "assets"), "ui/assets")] if (ROOT / "ui" / "assets").exists() else []) + ([(str(ROOT / "runtime" / "mpv"), "runtime/mpv")] if (ROOT / "runtime" / "mpv").exists() else []) + ([(str(ROOT / "engine" / "build" / "anime_engine.dll"), "engine"), (str(ROOT / "engine" / "build" / "engine_player.exe"), "engine"), (str(ROOT / "engine" / "build" / "anime_preview.dll"), "engine"), (r"C:\ProgramData\anaconda3\Library\bin\ffi.dll", ".")] if (ROOT / "engine" / "build" / "anime_engine.dll").exists() else []),
    hiddenimports=[
        "keyring.backends.Windows", "core.engine_v2.native", "core.plugins.wasm", "wasmtime", "ctypes", "_ctypes", "ctypes.util",
        "faster_whisper",
        "ctranslate2",
        "cv2",
        "pyscenedetect",
        "edge_tts",
        "onnxruntime",
    ] + list(_wasm_hidden) + list(_crypto_hidden) + list(_c2pa_hidden),
    hookspath=[str(ROOT / "packaging" / "hooks")],
    runtime_hooks=[],
    excludes=[
        "pytest", "tests", "tensorflow", "fsspec",
        "onnxruntime.quantization",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AnimeAIStudioFull",
    icon=str(ROOT / "icon.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="AnimeAIStudioFull",
)







