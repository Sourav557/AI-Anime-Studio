# Full studio build with AI/transcription modules and a lean dependency graph.
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(ROOT / "prompts"), "prompts")] if (ROOT / "prompts").exists() else [],
    hiddenimports=[
        "keyring.backends.Windows",
        "faster_whisper",
        "ctranslate2",
        "cv2",
        "pyscenedetect",
        "edge_tts",
        "onnxruntime",
    ],
    hookspath=[str(ROOT / "packaging" / "hooks")],
    runtime_hooks=[],
    excludes=[
        "pytest", "tests", "tensorflow", "opentelemetry", "fsspec",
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
