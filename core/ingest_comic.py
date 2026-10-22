"""Comic and webtoon ingestion module using OpenCV for panel slicing."""
import logging
import os
from typing import Any, Dict, List, Optional
import cv2
import numpy as np
from core.project import Project, Segment, Visual

logger = logging.getLogger(__name__)

def slice_panels_from_image(image_path: str, output_dir: str, min_height: int = 100) -> List[str]:
    """Slice panels from vertical webtoon or comic page using horizontal whitespace gaps."""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Comic image not found: {image_path}")

    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Failed to read image {image_path}")

    h, w, _ = img.shape
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Threshold to find white / background spaces (whitespace row sum / width > 240)
    row_means = np.mean(gray, axis=1)
    is_whitespace = row_means > 235

    panels = []
    start_y = 0
    in_panel = False

    for y in range(h):
        if not is_whitespace[y] and not in_panel:
            start_y = y
            in_panel = True
        elif is_whitespace[y] and in_panel:
            end_y = y
            if (end_y - start_y) >= min_height:
                panels.append((start_y, end_y))
            in_panel = False

    if in_panel:
        end_y = h
        if (end_y - start_y) >= min_height:
            panels.append((start_y, end_y))

    if not panels:
        # Fallback: treat whole image as single panel
        panels = [(0, h)]

    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    panel_paths = []
    base_name = os.path.splitext(os.path.basename(image_path))[0]

    for idx, (sy, ey) in enumerate(panels, start=1):
        panel_img = img[sy:ey, 0:w]
        panel_filename = f"{base_name}_panel_{idx}.jpg"
        panel_path = os.path.join(output_dir, panel_filename)
        cv2.imwrite(panel_path, panel_img)
        panel_paths.append(panel_path)

    logger.info(f"Sliced {len(panel_paths)} panels from {image_path}")
    return panel_paths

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
