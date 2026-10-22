"""Caching utility using md5 hash of input files and settings."""
import hashlib
import json
import os
from typing import Any, Dict, Optional

def get_cache_key(source_path: str, settings: Dict[str, Any]) -> str:
    """Compute cache key based on file content/mtime/size and settings."""
    hasher = hashlib.md5()
    if os.path.exists(source_path):
        hasher.update(str(os.path.getmtime(source_path)).encode("utf-8"))
        hasher.update(str(os.path.getsize(source_path)).encode("utf-8"))

    settings_str = json.dumps(settings, sort_keys=True)
    hasher.update(settings_str.encode("utf-8"))
    return hasher.hexdigest()

def get_cached_result(cache_dir: str, cache_key: str) -> Optional[Any]:
    """Retrieve cached result if exists."""
    path = os.path.join(cache_dir, f"{cache_key}.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None

def set_cached_result(cache_dir: str, cache_key: str, data: Any) -> None:
    """Save result to cache directory."""
    if not os.path.exists(cache_dir):
        os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"{cache_key}.json")
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass
