"""Generate real static thumbnails for built-in asset packs."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "assets" / "packs"
SIZE = (320, 180)


def font(size=20, bold=False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    try:
        return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)
    except OSError:
        return ImageFont.load_default()


def base(color=(18, 18, 28)):
    image = Image.new("RGB", SIZE, color)
    draw = ImageDraw.Draw(image)
    return image, draw


def make_title(item):
    image, draw = base((22, 22, 36))
    draw.rectangle((0, 0, SIZE[0], 5), fill=(124, 92, 255))
    draw.text((16, 30), "TITLE", font=font(13, True), fill=(150, 130, 255))
    text = str(item.get("render", {}).get("text", item["name"]))
    draw.text((16, 66), text[:22], font=font(30, True), fill="white")
    draw.text((16, 126), item["name"], font=font(16), fill=(190, 190, 205))
    draw.text((16, 150), "Titles", font=font(13), fill=(120, 120, 140))
    return image


def make_transition(item):
    image, draw = base((14, 20, 30))
    for x in range(SIZE[0]):
        t = x / SIZE[0]
        draw.line((x, 0, x, SIZE[1]), fill=(int(20 + 60 * t),
                                            int(30 + 90 * t),
                                            int(45 + 150 * t)))
    draw.polygon([(100, 90), (160, 60), (160, 120)], fill=(255, 255, 255))
    draw.polygon([(220, 90), (160, 60), (160, 120)], fill=(120, 200, 255))
    draw.text((12, 12), item["render"].get("style", "fade").upper(),
              font=font(12, True), fill=(230, 230, 255))
    draw.text((12, 142), item["name"][:24], font=font(15), fill="white")
    return image


def make_overlay(asset_dir: Path, item):
    image, draw = base((14, 14, 22))
    entry = asset_dir / str(item.get("entry", ""))
    if entry.is_file():
        try:
            with Image.open(entry) as source:
                source = source.convert("RGBA")
                source.thumbnail((SIZE[0] - 20, SIZE[1] - 20))
                image.paste(source, ((SIZE[0] - source.width) // 2,
                                     (SIZE[1] - source.height) // 2), source)
        except OSError:
            pass
    draw.rectangle((0, 0, SIZE[0], 5), fill=(245, 158, 11))
    draw.text((10, 12), "OVERLAY", font=font(12, True), fill=(245, 180, 80))
    draw.text((10, 150), item["name"][:28], font=font(15), fill="white")
    return image


def make_lut(item):
    image = Image.new("RGB", SIZE)
    draw = ImageDraw.Draw(image)
    for x in range(SIZE[0]):
        for y in range(0, SIZE[1], 4):
            r = int(20 + 210 * x / SIZE[0])
            g = int(30 + 160 * y / SIZE[1])
            b = int(60 + 140 * (1 - x / SIZE[0]))
            draw.rectangle((x, y, x, y + 3), fill=(r, g, b))
    draw.rectangle((0, 0, SIZE[0], 5), fill=(52, 211, 153))
    draw.text((10, 14), "LUT", font=font(12, True), fill="white")
    draw.text((10, 146), item["name"], font=font(16), fill="white")
    return image


def main():
    count = 0
    for manifest_path in PACKS.glob("*/manifest.json"):
        pack_dir = manifest_path.parent
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        thumb_dir = pack_dir / "thumbnails"
        thumb_dir.mkdir(exist_ok=True)
        for item in data.get("items", []):
            kind = item.get("type")
            if kind == "title":
                image = make_title(item)
            elif kind == "transition":
                image = make_transition(item)
            elif kind == "overlay":
                image = make_overlay(pack_dir, item)
            elif kind == "lut":
                image = make_lut(item)
            else:
                continue
            name = item["id"].replace(".", "_") + ".png"
            image.save(thumb_dir / name)
            item["thumbnail"] = f"thumbnails/{name}"
            count += 1
        manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"generated {count} thumbnails")


if __name__ == "__main__":
    main()
