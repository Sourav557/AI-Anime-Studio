"""Local asset pack registry."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, List, Optional

from core.assets.schema import (
    AssetDefinition, AssetPackError, PackDefinition, load_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACK_ROOT = ROOT / "assets" / "packs"


class AssetRegistry:
    def __init__(self, root: Optional[str] = None):
        self.root = Path(root or os.environ.get(
            "ANIME_ASSET_PACK_ROOT", str(DEFAULT_PACK_ROOT)))
        self.packs: List[PackDefinition] = []
        self.errors: List[str] = []
        self.refresh()

    def refresh(self) -> "AssetRegistry":
        self.packs = []
        self.errors = []
        if not self.root.is_dir():
            return self
        for path in sorted(self.root.iterdir()):
            if not path.is_dir() or path.name.startswith("."):
                continue
            try:
                self.packs.append(load_manifest(str(path)))
            except AssetPackError as exc:
                self.errors.append(f"{path.name}: {exc}")
        return self

    def assets(self, asset_type: str = "", query: str = "",
               category: str = "") -> List[AssetDefinition]:
        rows = [asset for pack in self.packs for asset in pack.assets]
        if asset_type:
            rows = [row for row in rows if row.type == asset_type]
        if category:
            wanted = category.lower()
            rows = [row for row in rows if wanted in row.category.lower()]
        if query:
            needle = query.lower()
            rows = [row for row in rows
                    if needle in row.name.lower()
                    or needle in row.category.lower()
                    or needle in row.id.lower()]
        return rows

    def types(self) -> List[str]:
        return sorted({asset.type for pack in self.packs
                       for asset in pack.assets})

    def categories(self) -> List[str]:
        return sorted({asset.category for pack in self.packs
                       for asset in pack.assets})

    def get(self, asset_id: str) -> Optional[AssetDefinition]:
        return next((asset for pack in self.packs for asset in pack.assets
                     if asset.id == asset_id), None)

    def get_pack(self, pack_id: str) -> Optional[PackDefinition]:
        return next((pack for pack in self.packs if pack.id == pack_id), None)
