# PyInstaller build specification for Anime AI Studio.
# Run from the repository root:
#   venv\Scripts\python.exe -m PyInstaller --noconfirm --clean packaging\anime_ai_studio.spec
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

hiddenimports = ["keyring.backends.Windows"]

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
    hookspath=[str(ROOT / "packaging" / "hooks")],
    runtime_hooks=[],
    excludes=["pytest", "tests", "onnxruntime.quantization",
              "tensorflow", "opentelemetry", "fsspec"],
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
