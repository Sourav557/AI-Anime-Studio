"""Convert the public comix-v0.1 page shards to YOLOX COCO splits."""
import json
import tarfile
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


def _boxes(page: dict, source: str) -> List[Tuple[float, float, float, float]]:
    data = page.get("detections", {}).get(source, {})
    result = []
    for panel in data.get("panels", []):
        bbox = panel.get("bbox")
        if bbox and len(bbox) == 4:
            result.append(tuple(float(value) for value in bbox))
    return result


def iter_page_records(tar_paths: Iterable[Path], source: str = "fasterrcnn"):
    for tar_path in tar_paths:
        with tarfile.open(tar_path, "r") as archive:
            members = {m.name: m for m in archive.getmembers() if m.isfile()}
            for name, member in members.items():
                if not name.endswith(".json"):
                    continue
                stem = name[:-5]
                image_member = members.get(stem + ".jpg")
                if image_member is None:
                    continue
                page = json.loads(archive.extractfile(member).read())
                image = page.get("image", {})
                width = int(image.get("width", 0))
                height = int(image.get("height", 0))
                boxes = _boxes(page, source)
                if width <= 0 or height <= 0 or not boxes:
                    continue
                image_bytes = archive.extractfile(image_member).read()
                yield page, boxes, f"{stem}.jpg", image_bytes


def convert_comix(
    tars_dir: str,
    output_dir: str,
    source: str = "fasterrcnn",
    min_panels: int = 1,
) -> Dict[str, int]:
    tars = sorted(Path(tars_dir).glob("*.tar"))
    if not tars:
        raise FileNotFoundError(f"No .tar shards found in {tars_dir}")
    out = Path(output_dir)
    splits = {
        name: {"images": [], "annotations": []}
        for name in ("train", "val", "test")
    }
    image_id = 1
    annotation_id = 1
    counts: Dict[str, int] = {}
    for page, boxes, image_name, image_bytes in iter_page_records(tars, source):
        if len(boxes) < min_panels:
            continue
        split = str(page.get("split", "train")).lower()
        split = "val" if split in ("validation", "valid") else split
        if split not in splits:
            split = "train"
        width = int(page["image"]["width"])
        height = int(page["image"]["height"])
        page_id = str(page.get("page_id") or Path(image_name).stem)
        target_name = f"{page_id}.jpg"
        target_dir = out / f"{split}2017"
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / target_name).write_bytes(image_bytes)
        splits[split]["images"].append({
            "id": image_id,
            "file_name": target_name,
            "width": width,
            "height": height,
        })
        for x1, y1, x2, y2 in boxes:
            x1, y1 = max(0.0, x1), max(0.0, y1)
            x2, y2 = min(float(width), x2), min(float(height), y2)
            if x2 <= x1 or y2 <= y1:
                continue
            splits[split]["annotations"].append({
                "id": annotation_id,
                "image_id": image_id,
                "category_id": 1,
                "bbox": [x1, y1, x2 - x1, y2 - y1],
                "area": (x2 - x1) * (y2 - y1),
                "iscrowd": 0,
            })
            annotation_id += 1
        image_id += 1
        counts[split] = counts.get(split, 0) + 1
    annotation_dir = out / "annotations"
    annotation_dir.mkdir(parents=True, exist_ok=True)
    for split, data in splits.items():
        (annotation_dir / f"instances_{split}2017.json").write_text(
            json.dumps({
                "info": {"description": "comix-v0.1 page panels"},
                "licenses": [],
                "images": data["images"],
                "annotations": data["annotations"],
                "categories": [{"id": 1, "name": "panel", "supercategory": "panel"}],
            }, indent=2),
            encoding="utf-8",
        )
    return counts
