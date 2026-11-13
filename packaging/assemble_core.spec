# Reliable first build: Assemble Core without optional AI/ML runtimes.
import shutil
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
IMAGE = ROOT / "icon.ico"
FFMPEG_DIR = Path(shutil.which("ffmpeg") or "ffmpeg").resolve().parent
FFPROBE_DIR = Path(shutil.which("ffprobe") or "ffprobe").resolve().parent
binaries = []
if (FFMPEG_DIR / "ffmpeg.exe").exists():
    binaries.append((str(FFMPEG_DIR / "ffmpeg.exe"), "ffmpeg"))
if (FFPROBE_DIR / "ffprobe.exe").exists():
    binaries.append((str(FFPROBE_DIR / "ffprobe.exe"), "ffmpeg"))

a = Analysis(
    [str(ROOT / "assemble_core.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=[],
    hiddenimports=["keyring.backends.Windows", "cv2"],
    hookspath=[str(ROOT / "packaging" / "hooks")],
    runtime_hooks=[],
    excludes=[
        "pytest", "tests", "faster_whisper", "ctranslate2", "onnxruntime",
        "onnx", "torch", "torchaudio", "tensorflow", "opentelemetry",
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
