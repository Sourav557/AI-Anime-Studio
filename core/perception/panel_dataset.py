"""Convert comic panel annotations to YOLOX-compatible YOLO labels."""
import json
import random
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass
class PanelImage:
    file_name: str
    width: int
    height: int
    boxes: List[Tuple[float, float, float, float]]
    group: str


def _annotation_box(annotation: dict) -> Optional[Tuple[float, float, float, float]]:
    bbox = annotation.get("bbox")
    if bbox and len(bbox) == 4:
        return tuple(float(value) for value in bbox)  # type: ignore[return-value]
    segmentation = annotation.get("segmentation")
    if isinstance(segmentation, list):
        points = [point for polygon in segmentation for point in polygon]
        if len(points) >= 4:
            xs, ys = points[::2], points[1::2]
            return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    return None


def _safe_image_name(file_name: str) -> str:
    return Path(file_name).as_posix().replace("/", "__")


def _group_key(file_name: str, pattern: Optional[str]) -> str:
    if pattern:
        match = re.search(pattern, Path(file_name).name)
        if match:
            return match.group(1) if match.groups() else match.group(0)
    return Path(file_name).name


def load_coco(
    coco_path: str,
    category_names: Optional[Sequence[str]] = None,
    group_regex: Optional[str] = None,
) -> List[PanelImage]:
    with open(coco_path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    categories = {row["id"]: row.get("name", "") for row in payload.get("categories", [])}
    allowed = set(category_names or [])
    by_image: Dict[int, List[Tuple[float, float, float, float]]] = {}
    for annotation in payload.get("annotations", []):
        if allowed and categories.get(annotation.get("category_id")) not in allowed:
            continue
        box = _annotation_box(annotation)
        if box and box[2] > 0 and box[3] > 0:
            by_image.setdefault(annotation["image_id"], []).append(box)
    images = []
    for image in payload.get("images", []):
        boxes = by_image.get(image["id"], [])
        if not boxes:
            continue
        images.append(PanelImage(
            file_name=image["file_name"],
            width=int(image["width"]),
            height=int(image["height"]),
            boxes=boxes,
            group=_group_key(image["file_name"], group_regex),
        ))
    return images


def split_images(
    images: Sequence[PanelImage],
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, List[PanelImage]]:
    groups = sorted({image.group for image in images})
    rng = random.Random(seed)
    rng.shuffle(groups)
    test_count = max(1, round(len(groups) * test_ratio)) if test_ratio else 0
    val_count = max(1, round(len(groups) * val_ratio)) if val_ratio else 0
    if test_count + val_count >= len(groups):
        val_count = max(0, len(groups) - test_count - 1)
    test_groups = set(groups[:test_count])
    val_groups = set(groups[test_count:test_count + val_count])
    train_groups = set(groups[test_count + val_count:])
    split = {"train": [], "val": [], "test": []}
    for image in images:
        if image.group in test_groups:
            split["test"].append(image)
        elif image.group in val_groups:
            split["val"].append(image)
        else:
            split["train"].append(image)
    return split


def yolo_label(image: PanelImage) -> str:
    lines = []
    for x, y, width, height in image.boxes:
        x1, y1 = max(0.0, x), max(0.0, y)
        x2 = min(float(image.width), x + width)
        y2 = min(float(image.height), y + height)
        if x2 <= x1 or y2 <= y1:
            continue
        cx = (x1 + x2) / 2 / image.width
        cy = (y1 + y2) / 2 / image.height
        nw = (x2 - x1) / image.width
        nh = (y2 - y1) / image.height
        lines.append(f"0 {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")
    return "\n".join(lines)


def _write_coco_split(
    rows: Sequence[PanelImage],
    images_dir: str,
    output_dir: Path,
    split_name: str,
) -> None:
    image_dir = output_dir / f"{split_name}2017"
    image_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "info": {"description": "Anime AI Studio panel dataset"},
        "licenses": [],
        "images": [],
        "annotations": [],
        "categories": [{"id": 1, "name": "panel", "supercategory": "panel"}],
    }
    annotation_id = 1
    for image_id, row in enumerate(rows, start=1):
        source = Path(images_dir) / row.file_name
        if not source.exists():
            raise FileNotFoundError(f"Image missing: {source}")
        target = image_dir / _safe_image_name(row.file_name)
        if not target.exists():
            shutil.copy2(source, target)
        payload["images"].append({
            "id": image_id,
            "file_name": target.name,
            "width": row.width,
            "height": row.height,
        })
        for x, y, width, height in row.boxes:
            x = max(0.0, x)
            y = max(0.0, y)
            width = min(width, row.width - x)
            height = min(height, row.height - y)
            if width <= 0 or height <= 0:
                continue
            payload["annotations"].append({
                "id": annotation_id,
                "image_id": image_id,
                "category_id": 1,
                "bbox": [x, y, width, height],
                "area": width * height,
                "iscrowd": 0,
            })
            annotation_id += 1
    annotation_dir = output_dir / "annotations"
    annotation_dir.mkdir(parents=True, exist_ok=True)
    (annotation_dir / f"instances_{split_name}2017.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8")


def convert_coco(
    images_dir: str,
    coco_path: str,
    output_dir: str,
    category_names: Optional[Sequence[str]] = None,
    group_regex: Optional[str] = None,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
    copy_images: bool = True,
    format: str = "yolo",
) -> Dict[str, int]:
    images = load_coco(coco_path, category_names, group_regex)
    if not images:
        raise ValueError("No annotated images found in the COCO file.")
    split = split_images(images, val_ratio, test_ratio, seed)
    out = Path(output_dir)
    counts = {}
    if format == "coco":
        for split_name, rows in split.items():
            _write_coco_split(rows, images_dir, out, split_name)
            counts[split_name] = len(rows)
        return counts
    if format != "yolo":
        raise ValueError(f"Unknown dataset format: {format}")
    for split_name, rows in split.items():
        image_out = out / "images" / split_name
        label_out = out / "labels" / split_name
        image_out.mkdir(parents=True, exist_ok=True)
        label_out.mkdir(parents=True, exist_ok=True)
        path_lines = []
        for row in rows:
            source = Path(images_dir) / row.file_name
            if not source.exists():
                raise FileNotFoundError(f"Image missing: {source}")
            safe_name = _safe_image_name(row.file_name)
            target = image_out / safe_name
            if copy_images:
                if not target.exists():
                    shutil.copy2(source, target)
            else:
                target = source.resolve()
            path_lines.append(str(target))
            (label_out / f"{Path(safe_name).stem}.txt").write_text(
                yolo_label(row), encoding="utf-8")
        (out / f"{split_name}.txt").write_text("\n".join(path_lines) + "\n", encoding="utf-8")
        counts[split_name] = len(rows)
    (out / "dataset.yaml").write_text(
        f"path: {out.resolve()}\n"
        f"train: train.txt\nval: val.txt\ntest: test.txt\n"
        f"names:\n  0: panel\n",
        encoding="utf-8",
    )
    return counts
