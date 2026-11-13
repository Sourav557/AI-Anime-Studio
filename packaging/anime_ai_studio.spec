# PyInstaller build specification for Anime AI Studio.
# Run from the repository root:
#   venv\Scripts\python.exe -m PyInstaller --noconfirm --clean packaging\anime_ai_studio.spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent.parent

hiddenimports = []
for package in (
    "PySide6.QtSvg",
    "PySide6.QtMultimedia",
    "pyscenedetect",
    "faster_whisper",
    "edge_tts",
    "keyring.backends.Windows",
    "onnxruntime",
):
    try:
        hiddenimports += collect_submodules(package)
    except Exception:
        pass

datas = []
for folder in ("prompts", "models", "tools"):
    path = ROOT / folder
    if path.exists():
        datas.append((str(path), folder))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AnimeAIStudio",
    icon=str(ROOT / "icon.ico"),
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
    name="AnimeAIStudio",
)
