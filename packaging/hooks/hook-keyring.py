# PyInstaller override for the upstream keyring hook.
# The upstream hook fails on this environment; collect keyring backends
# explicitly so Windows Credential Manager remains available.
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = collect_submodules("keyring")
