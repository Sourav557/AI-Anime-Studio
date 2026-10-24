"""Convert native Manga109 XML frame annotations to COCO."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict


def _image_name(book: str, index: int) -> str:
    return f"{book}/{index:03d}.jpg"


def convert_manga109(root_dir: str, output_json: str) -> Dict[str, int]:
    root = Path(root_dir)
    annotations_dir = root / "annotations"
    images_dir = root / "images"
    if not annotations_dir.is_dir():
        raise FileNotFoundError(f"Manga109 annotations folder not found: {annotations_dir}")
    if not images_dir.is_dir():
        raise FileNotFoundError(f"Manga109 images folder not found: {images_dir}")

    payload = {
        "info": {"description": "Manga109 frame annotations"},
        "licenses": [],
        "images": [],
        "annotations": [],
        "categories": [{"id": 1, "name": "panel", "supercategory": "panel"}],
    }
    image_id = 1
    annotation_id = 1
    books = 0
    pages = 0
    for xml_path in sorted(annotations_dir.glob("*.xml")):
        tree = ET.parse(xml_path)
        book = tree.getroot()
        book_name = book.attrib.get("title") or xml_path.stem
        books += 1
        pages_node = book.find("pages")
        if pages_node is None:
            continue
        for page in pages_node.findall("page"):
            index = int(page.attrib["index"])
            width = int(page.attrib["width"])
            height = int(page.attrib["height"])
            image_path = images_dir / book_name / f"{index:03d}.jpg"
            if not image_path.exists():
                raise FileNotFoundError(f"Manga109 page image missing: {image_path}")
            image_id_value = image_id
            payload["images"].append({
                "id": image_id_value,
                "file_name": _image_name(book_name, index),
                "width": width,
                "height": height,
            })
            image_id += 1
            for frame in page.findall("frame"):
                xmin = max(0, int(frame.attrib["xmin"]))
                ymin = max(0, int(frame.attrib["ymin"]))
                xmax = min(width, int(frame.attrib["xmax"]))
                ymax = min(height, int(frame.attrib["ymax"]))
                if xmax <= xmin or ymax <= ymin:
                    continue
                payload["annotations"].append({
                    "id": annotation_id,
                    "image_id": image_id_value,
                    "category_id": 1,
                    "bbox": [xmin, ymin, xmax - xmin, ymax - ymin],
                    "area": (xmax - xmin) * (ymax - ymin),
                    "iscrowd": 0,
                })
                annotation_id += 1
            pages += 1

    if not payload["images"]:
        raise ValueError("No Manga109 pages found.")
    Path(output_json).parent.mkdir(parents=True, exist_ok=True)
    Path(output_json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return {
        "books": books,
        "pages": pages,
        "panels": len(payload["annotations"]),
    }
