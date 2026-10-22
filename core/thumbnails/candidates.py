"""Thumbnail candidate frame/panel extraction and scoring module."""
import logging
import os
import cv2
import numpy as np
from typing import Any, Dict, List, Optional
from core.project import Project, Segment
from core.ai.base import LLMProvider

logger = logging.getLogger(__name__)

def extract_candidates(project: Project, output_dir: str = "thumbs/candidates") -> List[str]:
    """Extract representative candidate frames or panels from segments."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    candidate_paths = []
    for seg in project.segments:
        source_file = seg.visual.file
        if not source_file or not os.path.exists(source_file):
            continue

        if seg.visual.type == "image":
            # Already an image panel
            candidate_paths.append(source_file)
        else:
            # Extract middle frame of clip using OpenCV
            cap = cv2.VideoCapture(source_file)
            if not cap.isOpened():
                continue
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            mid_sec = (seg.visual.start + seg.visual.end) / 2.0
            cap.set(cv2.CAP_PROP_POS_MSEC, mid_sec * 1000.0)
            ret, frame = cap.read()
            cap.release()

            if ret:
                out_path = os.path.join(output_dir, f"candidate_seg_{seg.id}.jpg")
                cv2.imwrite(out_path, frame)
                candidate_paths.append(out_path)

    return candidate_paths
