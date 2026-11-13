# Reliable first build: Assemble Core without optional AI/ML runtimes.
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
IMAGE = ROOT / "icon.ico"

a = Analysis(
    [str(ROOT / "assemble_core.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=["keyring.backends.Windows"],
    hookspath=[str(ROOT / "packaging" / "hooks")],
    runtime_hooks=[],
    excludes=[
        "pytest", "tests", "faster_whisper", "ctranslate2", "onnxruntime",
        "onnx", "cv2", "torch", "torchaudio", "tensorflow", "opentelemetry",
        "fsspec", "pyscenedetect", "anthropic", "openai", "ollama",
        "edge_tts", "PIL", "pypdfium2", "pandas", "matplotlib",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AnimeAIStudioAssembleCore",
    icon=str(IMAGE),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="AnimeAIStudioAssembleCore",
)
