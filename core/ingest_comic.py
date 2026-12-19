"""Comic and webtoon ingestion module using OpenCV for panel slicing."""
import logging
import os
from typing import Any, Dict, List

from core.perception.panels import PanelBox, detect_and_crop, get_panel_detector

logger = logging.getLogger(__name__)


def trim_white_margins(image_path: str, threshold: int = 246,
                       padding: int = 4) -> bool:
    """Crop uniform white page margins from a panel image in place."""
    from PIL import Image
    import numpy as np

    with Image.open(image_path) as source:
        image = source.convert("RGB")
    pixels = np.asarray(image)
    content = (pixels < threshold).any(axis=2)
    if not content.any():
        return False
    rows = np.flatnonzero(content.any(axis=1))
    cols = np.flatnonzero(content.any(axis=0))
    top, bottom = int(rows[0]), int(rows[-1]) + 1
    left, right = int(cols[0]), int(cols[-1]) + 1
    if top == 0 and left == 0 and bottom == pixels.shape[0] and right == pixels.shape[1]:
        return False
    box = (
        max(0, left - padding),
        max(0, top - padding),
        min(image.width, right + padding),
        min(image.height, bottom + padding),
    )
    image.crop(box).save(image_path)
    return True


def usable_panel(image_path: str, max_white: float = 0.50) -> bool:
    """Reject a crop that is mostly paper or a speech balloon, not artwork."""
    from PIL import Image
    import numpy as np

    with Image.open(image_path) as source:
        image = source.convert("RGB")
    if image.height < 200 and image.width / max(1, image.height) > 3.0:
        return False
    if image.height < 150 and image.width < 400:
        return False
    pixels = np.asarray(image)
    if pixels.size == 0:
        return False
    white = ((pixels > 245).all(axis=2)).mean()
    if white > max_white:
        return False
    return True


def comic_video_settings(image_path: str,
                         aspect: str = "auto") -> Dict[str, Any]:
    """Canvas settings for a comic render.

    ``aspect`` is "16:9" (1920x1080), "9:16" (1080x1920), or "auto"
    (match the first page orientation, the previous behaviour).
    """
    from PIL import Image

    if aspect not in ("16:9", "9:16"):
        with Image.open(image_path) as page:
            width, height = page.size
        aspect = "9:16" if height > width else "16:9"
    width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    return {
        "width": width, "height": height,
        "resolution": f"{width}x{height}", "aspect_ratio": aspect,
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
    from core.ingest_sources import natural_key
    image_files = sorted([
        os.path.join(folder_path, f) for f in os.listdir(folder_path)
        if f.lower().endswith(image_extensions)
    ], key=natural_key)

    if not image_files:
        raise ValueError(f"No comic images found in {folder_path}")

    all_panels = []
    for img_path in image_files:
        panels = slice_panels_from_image(img_path, output_panels_dir)
        for panel in panels:
            trim_white_margins(panel)
            if usable_panel(panel):
                all_panels.append(panel)
            else:
                os.remove(panel)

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

