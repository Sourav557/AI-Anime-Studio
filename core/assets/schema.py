"""Asset pack manifest validation and lookup."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ASSET_TYPES = {
    "title", "transition", "overlay", "sticker", "lut", "effect",
    "audio", "template",
}
REQUIRED_PACK = ("schema_version", "id", "name", "version", "items")
REQUIRED_ITEM = ("id", "type", "name")


class AssetPackError(ValueError):
    pass


def _safe_relative(value: str, field_name: str = "path") -> str:
    raw = str(value or "").replace("\\", "/").strip()
    if not raw or raw.startswith("/") or ".." in raw.split("/"):
        raise AssetPackError(f"Unsafe {field_name}: {value!r}")
    return raw


def _asset_path(pack_dir: Path, value: str) -> str:
    rel = _safe_relative(value)
    path = (pack_dir / rel).resolve()
    try:
        path.relative_to(pack_dir.resolve())
    except ValueError as exc:
        raise AssetPackError(f"Asset escapes pack: {value}") from exc
    return str(path)


@dataclass
class AssetDefinition:
    pack_id: str
    pack_name: str
    pack_version: str
    pack_dir: str
    item: Dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.item["id"])

    @property
    def type(self) -> str:
        return str(self.item["type"])

    @property
    def name(self) -> str:
        return str(self.item["name"])

    @property
    def category(self) -> str:
        return str(self.item.get("category", self.type.title()))

    @property
    def duration(self) -> float:
        try:
            return max(0.05, float(self.item.get("duration", 1.0)))
        except (TypeError, ValueError):
            return 1.0

    def file(self, key: str) -> str:
        value = str(self.item.get(key, "") or "")
        if not value:
            return ""
        return _asset_path(Path(self.pack_dir), value)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "pack_id": self.pack_id, "type": self.type,
            "name": self.name, "category": self.category,
            "duration": self.duration, "params": self.item.get("params", []),
            "thumbnail": self.file("thumbnail"), "preview": self.file("preview"),
            "entry": self.file("entry"), "render": self.item.get("render", {}),
        }


@dataclass
class PackDefinition:
    root: str
    manifest: Dict[str, Any]
    errors: List[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return str(self.manifest.get("id", ""))

    @property
    def name(self) -> str:
        return str(self.manifest.get("name", self.id))

    @property
    def assets(self) -> List[AssetDefinition]:
        rows = []
        for item in self.manifest.get("items", []):
            rows.append(AssetDefinition(
                self.id, self.name, str(self.manifest.get("version", "0")),
                self.root, item))
        return rows


def load_manifest(pack_dir: str) -> PackDefinition:
    root = Path(pack_dir)
    path = root / "manifest.json"
    if not path.is_file():
        raise AssetPackError(f"manifest.json missing in {pack_dir}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AssetPackError(f"Invalid manifest: {exc}") from exc
    if not isinstance(data, dict):
        raise AssetPackError("Manifest root must be an object.")
    for key in REQUIRED_PACK:
        if key not in data:
            raise AssetPackError(f"Manifest missing {key}")
    if not str(data.get("id", "")).strip():
        raise AssetPackError("Manifest id is empty.")
    if not isinstance(data.get("items"), list) or not data["items"]:
        raise AssetPackError("Manifest items must be a non-empty list.")
    seen = set()
    for item in data["items"]:
        if not isinstance(item, dict):
            raise AssetPackError("Manifest item must be an object.")
        for key in REQUIRED_ITEM:
            if key not in item:
                raise AssetPackError(f"Item missing {key}")
        if item["type"] not in ASSET_TYPES:
            raise AssetPackError(f"Unsupported asset type: {item['type']}")
        if item["id"] in seen:
            raise AssetPackError(f"Duplicate asset id: {item['id']}")
        seen.add(item["id"])
        for key in ("entry", "thumbnail", "preview"):
            if item.get(key):
                _safe_relative(str(item[key]), key)
    return PackDefinition(str(root), data)
