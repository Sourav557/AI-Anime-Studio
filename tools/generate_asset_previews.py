"""Generate small animated GIF previews for every built-in asset."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "assets" / "packs"
FRAMES = 8


def frames_for(path: Path):
    with Image.open(path) as source:
        base = source.convert("RGB").resize((320, 180))
    frames = []
    for index in range(FRAMES):
        t = index / max(1, FRAMES - 1)
        frame = base.copy()
        # subtle push-in and light sweep make a real animated preview
        scale = 1.0 + 0.06 * t
        width = int(frame.width * scale)
        height = int(frame.height * scale)
        zoomed = frame.resize((width, height))
        left = (width - frame.width) // 2
        top = (height - frame.height) // 2
        frame = zoomed.crop((left, top, left + frame.width,
                             top + frame.height))
        glow = ImageEnhance.Brightness(frame).enhance(1.0 + 0.08 * t)
        draw = ImageDraw.Draw(glow, "RGBA")
        x = int(-80 + t * 480)
        draw.rectangle((x, 0, x + 28, 180), fill=(255, 255, 255, 22))
        frames.append(glow)
    return frames


def main():
    count = 0
    for manifest_path in PACKS.glob("*/manifest.json"):
        pack_dir = manifest_path.parent
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        out = pack_dir / "previews"
        out.mkdir(exist_ok=True)
        for item in data.get("items", []):
            thumb = item.get("thumbnail")
            if not thumb:
                continue
            thumb_path = pack_dir / thumb
            if not thumb_path.is_file():
                continue
            name = item["id"].replace(".", "_") + ".gif"
            frames_for(thumb_path)[0].save(
                out / name, save_all=True,
                append_images=frames_for(thumb_path)[1:],
                duration=90, loop=0, optimize=True)
            item["preview"] = f"previews/{name}"
            count += 1
        manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"generated {count} animated previews")


if __name__ == "__main__":
    main()
