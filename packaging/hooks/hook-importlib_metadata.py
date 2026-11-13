# PyInstaller override for importlib_metadata on this environment.
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = collect_submodules("importlib_metadata")
