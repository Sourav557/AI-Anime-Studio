"""Convert animated GIF previews to real MP4 hover previews."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "assets" / "packs"
FFMPEG = "ffmpeg"


def main():
    count = 0
    for manifest_path in PACKS.glob("*/manifest.json"):
        pack = manifest_path.parent
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        out = pack / "previews"
        out.mkdir(exist_ok=True)
        for item in data.get("items", []):
            gif = str(item.get("preview", ""))
            if not gif.endswith(".gif"):
                continue
            source = pack / gif
            if not source.is_file():
                continue
            target = out / (source.stem + ".mp4")
            subprocess.run([
                FFMPEG, "-y", "-i", str(source), "-movflags", "+faststart",
                "-pix_fmt", "yuv420p", "-vf", "scale=320:180",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                str(target)], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, check=False)
            if target.is_file():
                item["preview_video"] = f"previews/{target.name}"
                count += 1
        manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"generated {count} MP4 previews")


if __name__ == "__main__":
    main()
