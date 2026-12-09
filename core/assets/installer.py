"""Safe local asset-pack installation and removal."""
from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

from core.assets.schema import AssetPackError, load_manifest


MAX_PACK_BYTES = 2 * 1024 * 1024 * 1024


def _safe_member(name: str) -> bool:
    raw = name.replace("\\", "/")
    return (raw and not raw.startswith("/")
            and ".." not in raw.split("/") and ":" not in raw.split("/")[0])


def install_pack(zip_path: str, root: str) -> str:
    """Install a pack ZIP atomically and return the installed pack id."""
    archive = Path(zip_path)
    if not archive.is_file():
        raise FileNotFoundError(zip_path)
    if archive.stat().st_size > MAX_PACK_BYTES:
        raise AssetPackError("Asset pack is too large.")
    root_path = Path(root)
    root_path.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="asset-pack-", dir=str(root_path)))
    try:
        with zipfile.ZipFile(archive) as handle:
            total = sum(info.file_size for info in handle.infolist())
            if total > MAX_PACK_BYTES:
                raise AssetPackError("Unpacked asset pack is too large.")
            for info in handle.infolist():
                if not _safe_member(info.filename):
                    raise AssetPackError(
                        f"Unsafe ZIP member: {info.filename}")
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise AssetPackError("Symlinks are not allowed in packs.")
            handle.extractall(temporary)
        manifest_path = temporary / "manifest.json"
        if not manifest_path.is_file():
            # Allow a single top-level folder.
            children = [path for path in temporary.iterdir()
                        if path.is_dir()]
            if len(children) == 1 and (children[0] / "manifest.json").is_file():
                manifest_path = children[0] / "manifest.json"
                source = children[0]
            else:
                raise AssetPackError("ZIP has no manifest.json at its root.")
        else:
            source = temporary
        manifest = load_manifest(str(source))
        pack_id = manifest.id
        if "/" in pack_id or "\\" in pack_id or pack_id in (".", ".."):
            raise AssetPackError(f"Unsafe pack id: {pack_id}")
        destination = root_path / pack_id
        if destination.exists():
            raise AssetPackError(f"Pack already installed: {pack_id}")
        source.rename(destination)
        return pack_id
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def uninstall_pack(pack_id: str, root: str) -> bool:
    path = (Path(root) / pack_id).resolve()
    root_path = Path(root).resolve()
    try:
        path.relative_to(root_path)
    except ValueError as exc:
        raise AssetPackError("Pack path escapes asset root.") from exc
    if not path.is_dir():
        return False
    shutil.rmtree(path)
    return True
