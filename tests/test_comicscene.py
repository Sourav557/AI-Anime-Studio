"""Tests for converting ComicScene panel boxes to masks."""
import json
import os

import cv2
import numpy as np

from core.perception.comicscene import convert_comicscene


def test_comicscene_boxes_to_masks(tmp_path):
    root = tmp_path / "ComicScene154"
    series = root / "Data" / "Alley_Oop"
    images = series / "images"
    images.mkdir(parents=True)
    image = np.full((120, 80, 3), 200, dtype=np.uint8)
    cv2.imwrite(str(images / "page_1.jpg"), image)
    payload = {"pages": [{
        "page_number": 1,
        "file_name": "page_1.jpg",
        "panels": [
            {"id": 1, "bbox": [5, 5, 75, 50]},
            {"id": 2, "bbox": [5, 60, 75, 110]},
        ],
    }]}
    (series / "Alley_Oop.json").write_text(json.dumps(payload), encoding="utf-8")
    counts = convert_comicscene(str(root), str(tmp_path / "out"))
    assert counts["train"] == 1
    mask = cv2.imread(str(tmp_path / "out" / "masks" / "Alley_Oop__page_1.png"), 0)
    assert mask.shape == (120, 80)
    assert int((mask > 0).sum()) > 0
    assert (tmp_path / "out" / "train.txt").exists()
