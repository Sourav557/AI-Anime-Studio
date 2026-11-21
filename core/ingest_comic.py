"""Comic and webtoon ingestion module using OpenCV for panel slicing."""
import logging
import os
from typing import Any, Dict, List

from core.perception.panels import PanelBox, detect_and_crop, get_panel_detector

logger = logging.getLogger(__name__)


def comic_video_settings(image_path: str) -> Dict[str, Any]:
    """Pick canvas settings that match the first page orientation."""
    from PIL import Image

    with Image.open(image_path) as page:
        width, height = page.size
    if height > width:
        return {
            "width": 1080, "height": 1920,
            "resolution": "1080x1920", "aspect_ratio": "9:16",
            "fps": 30, "frame_fill": "blur",
        }
    return {
        "width": 1920, "height": 1080,
        "resolution": "1920x1080", "aspect_ratio": "16:9",
        "fps": 30, "frame_fill": "blur",
    }


def slice_panels_with_boxes(
    image_path: str,
    output_dir: str,
    min_height: int = 100,
    settings: dict | None = None,
) -> tuple[List[str], List[PanelBox]]:
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Comic image not found: {image_path}")
    detector = get_panel_detector(settings)
    paths, boxes = detect_and_crop(
        image_path, output_dir, min_height=min_height, detector=detector)
    logger.info("Sliced %d panels from %s", len(paths), image_path)
    return paths, boxes


def slice_panels_from_image(image_path: str, output_dir: str, min_height: int = 100) -> List[str]:
    """Slice panels from vertical webtoon or comic page using horizontal whitespace gaps."""
    paths, _ = slice_panels_with_boxes(image_path, output_dir, min_height=min_height)
    return paths

def ingest_comic_folder(
    folder_path: str,
    output_panels_dir: str = "samples/panels"
) -> List[Dict[str, Any]]:
    """Ingest all images from comic folder, slice into panels, and return segment dicts."""
    if not os.path.exists(folder_path):
        raise FileNotFoundError(f"Comic folder not found: {folder_path}")

    image_extensions = (".png", ".jpg", ".jpeg", ".webp")
    image_files = sorted([
        os.path.join(folder_path, f) for f in os.listdir(folder_path)
        if f.lower().endswith(image_extensions)
    ])

    if not image_files:
        raise ValueError(f"No comic images found in {folder_path}")

    all_panels = []
    for img_path in image_files:
        panels = slice_panels_from_image(img_path, output_panels_dir)
        all_panels.extend(panels)

    segments = []
    for idx, panel_path in enumerate(all_panels, start=1):
        segments.append({
            "id": idx,
            "visual": {
                "type": "image",
                "file": panel_path,
                "start": 0.0,
                "end": 5.0,
                "crop": None
            },
            "dialogue": [],
            "analysis": "Webtoon panel action.",
            "narration": "",
            "word_budget": 15,
            "audio": {"file": None, "duration": None},
            "characters": [],
            "hook_score": None,
            "user_edited": False
        })

    return segments
