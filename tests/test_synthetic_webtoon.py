"""Tests for synthetic webtoon segmentation data."""
import json
import os

import cv2
import numpy as np

from core.perception.mask_dataset import discover_pairs, write_manifest
from core.perception.segmentation import boxes_to_mask, mask_to_boxes
from core.perception.segmentation_dataset import normalize_dataset, normalize_mask
from core.perception.synthetic_webtoon import build_strip, generate_dataset


def make_panels(tmp_path):
    paths = []
    colors = [(40, 80, 160), (160, 80, 40), (60, 140, 80)]
    for index, color in enumerate(colors):
        image = np.full((240, 320, 3), color, dtype=np.uint8)
        cv2.line(image, (20, 20), (300, 220), (255, 255, 255), 4)
        path = tmp_path / f"panel_{index}.png"
        cv2.imwrite(str(path), image)
        paths.append(str(path))
    return paths


def test_build_strip_has_separate_components(tmp_path):
    panels = make_panels(tmp_path)
    image_path = str(tmp_path / "strip.png")
    mask_path = str(tmp_path / "strip_mask.png")
    meta = build_strip(panels, image_path, mask_path, width=480)
    assert len(meta["boxes"]) == 3
    mask = cv2.imread(mask_path, 0)
    assert mask.shape == (meta["height"], 480)
    assert len(mask_to_boxes(mask)) == 3


def test_generate_dataset(tmp_path):
    panels = make_panels(tmp_path)
    output = tmp_path / "dataset"
    manifest = generate_dataset(panels, str(output), count=4, width=480)
    assert manifest["count"] == 4
    payload = json.loads((output / "annotations.json").read_text(encoding="utf-8"))
    assert len(payload["images"]) == 4
    assert len(payload["annotations"]) >= 8
    for image in payload["images"]:
        assert (output / "images" / image["file_name"]).exists()
        assert (output / "masks" / image["mask_file"]).exists()


def test_external_mask_manifest_split(tmp_path):
    images = tmp_path / "images"
    masks = tmp_path / "masks"
    images.mkdir()
    masks.mkdir()
    for group in ("series_a", "series_b", "series_c"):
        for page in range(2):
            stem = f"{group}_{page:03d}"
            image = np.full((100, 100, 3), 80, dtype=np.uint8)
            mask = np.zeros((100, 100), dtype=np.uint8)
            mask[20:80, 20:80] = 255
            cv2.imwrite(str(images / f"{stem}.png"), image)
            cv2.imwrite(str(masks / f"{stem}.png"), mask)
    pairs = discover_pairs(str(images), str(masks))
    assert len(pairs) == 6
    counts = write_manifest(
        pairs, str(tmp_path / "out"), group_regex=r"^(.*?)_\d+$")
    assert counts["groups"] == 3
    assert sum(counts[name] for name in ("train", "val", "test")) == 6


def test_normalize_mask_and_dataset(tmp_path):
    mask = np.zeros((20, 20), dtype=np.uint8)
    mask[5:15, 5:15] = 255
    normalized = normalize_mask(mask)
    assert set(np.unique(normalized)) == {0, 1}

    images = tmp_path / "images"
    masks = tmp_path / "masks"
    images.mkdir()
    masks.mkdir()
    cv2.imwrite(str(images / "p001.png"), np.full((20, 20, 3), 80, dtype=np.uint8))
    cv2.imwrite(str(masks / "p001.png"), mask)
    manifest = normalize_dataset(
        str(images), str(masks), str(tmp_path / "out"),
        class_names=["background", "panel"], license_note="test")
    assert manifest["count"] == 1
    assert (tmp_path / "out" / "masks" / "p001.png").exists()
    assert set(np.unique(cv2.imread(
        str(tmp_path / "out" / "masks" / "p001.png"), 0))) == {0, 1}


def test_boxes_mask_roundtrip(tmp_path):
    mask = boxes_to_mask([(10, 10, 100, 80), (10, 120, 100, 80)], 200, 220)
    boxes = mask_to_boxes(mask, min_area=50)
    assert boxes == [(10, 10, 100, 80), (10, 120, 100, 80)]
