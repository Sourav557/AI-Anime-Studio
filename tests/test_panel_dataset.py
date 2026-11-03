"""Tests for panel dataset conversion and YOLOX ONNX inference."""
import io
import json
import os
import tarfile

import cv2
import numpy as np

from core.perception.comix import convert_comix
from core.perception.manga109 import convert_manga109
from core.perception.panel_dataset import convert_coco, load_coco, split_images
from core.perception.panels import (
    HybridPanelDetector, PagePanelSplitter, PanelBox, WebtoonStripDetector,
    YOLOXOnnxDetector, associate_text_boxes, clean_panel_boxes,
    get_panel_detector, looks_like_text_box, order_panel_boxes,
)


def _write_page(path, width=200, height=300):
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (10, 10), (190, 140), (0, 0, 0), -1)
    cv2.imwrite(str(path), image)


def test_convert_coco_to_yolo(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    for index in range(4):
        _write_page(images / f"vol{index // 2}_page{index}.jpg")
    payload = {
        "images": [
            {"id": index, "file_name": f"vol{index // 2}_page{index}.jpg",
             "width": 200, "height": 300}
            for index in range(4)
        ],
        "annotations": [
            {"id": index, "image_id": index, "category_id": 1,
             "bbox": [10, 10, 180, 130]}
            for index in range(4)
        ],
        "categories": [{"id": 1, "name": "panel"}],
    }
    coco = tmp_path / "annotations.json"
    coco.write_text(json.dumps(payload), encoding="utf-8")
    out = tmp_path / "dataset"
    counts = convert_coco(
        str(images), str(coco), str(out), category_names=["panel"],
        group_regex=r"^(vol\d+)", val_ratio=0.0, test_ratio=0.0, seed=1)
    assert counts["train"] == 4
    labels = list((out / "labels" / "train").glob("*.txt"))
    assert len(labels) == 4
    values = labels[0].read_text(encoding="utf-8").strip().split()
    assert values[0] == "0"
    assert abs(float(values[3]) - 0.9) < 1e-6
    assert (out / "dataset.yaml").exists()


def test_convert_coco_for_yolox(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    _write_page(images / "book1_page1.jpg")
    payload = {
        "images": [{"id": 1, "file_name": "book1_page1.jpg", "width": 200, "height": 300}],
        "annotations": [{"id": 1, "image_id": 1, "category_id": 1,
                         "bbox": [10, 10, 100, 100]}],
        "categories": [{"id": 1, "name": "panel"}],
    }
    coco = tmp_path / "annotations.json"
    coco.write_text(json.dumps(payload), encoding="utf-8")
    out = tmp_path / "coco_dataset"
    counts = convert_coco(
        str(images), str(coco), str(out), category_names=["panel"],
        val_ratio=0.0, test_ratio=0.0, format="coco")
    assert counts["train"] == 1
    annotation = json.loads(
        (out / "annotations" / "instances_train2017.json").read_text(encoding="utf-8"))
    assert annotation["images"][0]["file_name"] == "book1_page1.jpg"
    assert annotation["annotations"][0]["bbox"] == [10.0, 10.0, 100.0, 100.0]


def test_grouped_split_has_no_leakage(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    for index in range(6):
        _write_page(images / f"book{index // 2}_p{index}.jpg")
    payload = {
        "images": [
            {"id": index, "file_name": f"book{index // 2}_p{index}.jpg",
             "width": 200, "height": 300}
            for index in range(6)
        ],
        "annotations": [
            {"id": index, "image_id": index, "category_id": 1,
             "bbox": [10, 10, 100, 100]}
            for index in range(6)
        ],
        "categories": [{"id": 1, "name": "panel"}],
    }
    coco = tmp_path / "annotations.json"
    coco.write_text(json.dumps(payload), encoding="utf-8")
    records = load_coco(str(coco), ["panel"], group_regex=r"^(book\d+)")
    split = split_images(records, val_ratio=0.34, test_ratio=0.34, seed=2)
    groups = {name: {row.group for row in rows} for name, rows in split.items()}
    assert groups["train"].isdisjoint(groups["val"])
    assert groups["train"].isdisjoint(groups["test"])
    assert groups["val"].isdisjoint(groups["test"])


def test_manga109_xml_conversion(tmp_path):
    root = tmp_path / "Manga109"
    for book in ("BookA", "BookB"):
        image_dir = root / "images" / book
        image_dir.mkdir(parents=True)
        _write_page(image_dir / "000.jpg")
        annotation_dir = root / "annotations"
        annotation_dir.mkdir(parents=True, exist_ok=True)
        (annotation_dir / f"{book}.xml").write_text(
            f'<book title="{book}"><pages>'
            '<page index="0" width="200" height="300">'
            '<frame id="1" xmin="10" ymin="10" xmax="190" ymax="140"/>'
            '</page></pages></book>',
            encoding="utf-8",
        )
    coco = tmp_path / "manga109.json"
    stats = convert_manga109(str(root), str(coco))
    assert stats == {"books": 2, "pages": 2, "panels": 2}
    payload = json.loads(coco.read_text(encoding="utf-8"))
    assert {row["file_name"] for row in payload["images"]} == {
        "BookA/000.jpg", "BookB/000.jpg"}
    assert payload["annotations"][0]["bbox"] == [10, 10, 180, 130]


def test_nested_images_do_not_collide(tmp_path):
    images = tmp_path / "images"
    for book in ("BookA", "BookB"):
        directory = images / book
        directory.mkdir(parents=True)
        _write_page(directory / "001.jpg")
    payload = {
        "images": [
            {"id": 1, "file_name": "BookA/001.jpg", "width": 200, "height": 300},
            {"id": 2, "file_name": "BookB/001.jpg", "width": 200, "height": 300},
        ],
        "annotations": [
            {"id": 1, "image_id": 1, "category_id": 1, "bbox": [10, 10, 100, 100]},
            {"id": 2, "image_id": 2, "category_id": 1, "bbox": [10, 10, 100, 100]},
        ],
        "categories": [{"id": 1, "name": "panel"}],
    }
    coco = tmp_path / "annotations.json"
    coco.write_text(json.dumps(payload), encoding="utf-8")
    out = tmp_path / "out"
    convert_coco(str(images), str(coco), str(out), category_names=["panel"],
                 group_regex=r"^(Book[AB])", val_ratio=0.0, test_ratio=0.0,
                 format="coco")
    names = list((out / "train2017").glob("*.jpg"))
    assert len(names) == 2
    assert len({name.name for name in names}) == 2


def test_comix_tar_conversion(tmp_path):
    tar_path = tmp_path / "pages-train-00000.tar"
    image = np.full((300, 200, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (10, 10), (190, 140), (0, 0, 0), -1)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    payload = {
        "page_id": "c00001_p000",
        "book_id": "c00001",
        "split": "train",
        "image": {"file": "c00001_p000.jpg", "width": 200, "height": 300},
        "detections": {"fasterrcnn": {"panels": [{"bbox": [10, 10, 190, 140]}]}},
    }
    with tarfile.open(tar_path, "w") as archive:
        for name, data in (
            ("c00001_p000.json", json.dumps(payload).encode()),
            ("c00001_p000.jpg", encoded.tobytes()),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    out = tmp_path / "comix"
    counts = convert_comix(str(tmp_path), str(out))
    assert counts == {"train": 1}
    coco = json.loads((out / "annotations" / "instances_train2017.json").read_text())
    assert coco["images"][0]["file_name"] == "c00001_p000.jpg"
    assert coco["annotations"][0]["bbox"] == [10.0, 10.0, 180.0, 130.0]


def test_webtoon_strip_splitter(tmp_path):
    image = np.full((1000, 200, 3), 255, dtype=np.uint8)
    for top, bottom in ((100, 300), (400, 600), (700, 900)):
        cv2.rectangle(image, (0, top), (199, bottom), (0, 0, 0), -1)
    path = tmp_path / "strip.jpg"
    cv2.imwrite(str(path), image)
    boxes = WebtoonStripDetector(min_gap=10).detect(str(path), min_height=20)
    assert len(boxes) == 3


def test_webtoon_dark_gutters(tmp_path):
    image = np.zeros((3000, 800, 3), dtype=np.uint8)
    for top, bottom in ((100, 700), (1000, 1600), (1900, 2500)):
        image[top:bottom, 50:750] = 200
        cv2.putText(image, "PANEL", (100, top + 100),
                    cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)
    path = tmp_path / "dark_strip.jpg"
    cv2.imwrite(str(path), image)
    boxes = WebtoonStripDetector().detect(str(path), min_height=20)
    assert len(boxes) == 3


def test_page_panel_splitter(tmp_path):
    image = np.full((1000, 800, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (40, 40), (760, 380), (50, 60, 70), -1)
    cv2.rectangle(image, (40, 450), (360, 950), (50, 60, 70), -1)
    cv2.rectangle(image, (400, 450), (760, 950), (50, 60, 70), -1)
    path = tmp_path / "page.jpg"
    cv2.imwrite(str(path), image)
    boxes = PagePanelSplitter(min_gap=10).detect(str(path), min_height=30)
    assert len(boxes) == 3


def test_text_box_is_attached_to_panel():
    gray = np.full((400, 300), 255, dtype=np.uint8)
    gray[100:380, 0:300] = 80
    for y in range(20, 80, 15):
        cv2.line(gray, (20, y), (280, y), 0, 3)
    image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    text = PanelBox(0, 10, 300, 70, 0.5)
    panel = PanelBox(0, 100, 300, 280, 0.8)
    result = associate_text_boxes([text, panel], 300, 400, gray, image)
    assert len(result) == 1
    assert result[0].y <= 10


def test_panel_reading_order():
    boxes = [
        PanelBox(100, 0, 80, 80, 0.8),
        PanelBox(0, 0, 80, 80, 0.8),
        PanelBox(0, 200, 80, 80, 0.8),
    ]
    ltr = order_panel_boxes(boxes)
    assert [box.x for box in ltr[:2]] == [0, 100]
    rtl = order_panel_boxes(boxes, right_to_left=True)
    assert [box.x for box in rtl[:2]] == [100, 0]


def test_blank_box_filter():
    gray = np.full((300, 300), 255, dtype=np.uint8)
    gray[100:250, 50:250] = 40
    cv2.line(gray, (60, 110), (240, 240), 220, 3)
    boxes = [
        PanelBox(0, 0, 300, 60, 0.9),   # blank white strip
        PanelBox(50, 100, 200, 150, 0.8),
    ]
    cleaned = clean_panel_boxes(boxes, 300, 300, gray=gray)
    assert len(cleaned) == 1
    assert cleaned[0].y == 100


def test_text_box_filter():
    gray = np.full((200, 200), 255, dtype=np.uint8)
    for y in range(30, 170, 20):
        cv2.line(gray, (20, y), (180, y), 0, 3)
    color = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    assert looks_like_text_box(gray, color, page_area=300000) is True
    colored = np.full((200, 200, 3), (40, 120, 180), dtype=np.uint8)
    assert looks_like_text_box(cv2.cvtColor(colored, cv2.COLOR_BGR2GRAY), colored,
                               page_area=300000) is False


def test_empty_detection_falls_back_to_single_scene():
    gray = np.full((1000, 800), 255, dtype=np.uint8)
    cv2.circle(gray, (400, 500), 120, 80, -1)
    boxes = clean_panel_boxes([], 800, 1000, gray=gray)
    assert len(boxes) == 1
    assert (boxes[0].width, boxes[0].height) == (800, 1000)


def test_blank_box_is_not_returned():
    gray = np.full((500, 500), 255, dtype=np.uint8)
    boxes = [PanelBox(0, 0, 500, 500, 0.9)]
    cleaned = clean_panel_boxes(boxes, 500, 500, gray=gray)
    assert cleaned == []


def test_clean_panel_boxes_removes_strip_artifacts():
    boxes = [
        PanelBox(0, 0, 1000, 5, 0.9),
        PanelBox(10, 10, 200, 200, 0.8),
        PanelBox(0, 300, 1000, 10, 0.7),
    ]
    cleaned = clean_panel_boxes(boxes, 1000, 1000)
    assert len(cleaned) == 1
    assert cleaned[0].width == 200


class _FailBase:
    def detect(self, image_path, min_height=100):
        raise AssertionError("Strip detector should be used for tall images")


def test_hybrid_uses_strip_for_tall(tmp_path):
    image = np.full((1000, 200, 3), 255, dtype=np.uint8)
    for top, bottom in ((100, 300), (400, 600), (700, 900)):
        cv2.rectangle(image, (0, top), (199, bottom), (0, 0, 0), -1)
        cv2.line(image, (20, top + 20), (180, bottom - 20), (240, 240, 240), 3)
    path = tmp_path / "strip.jpg"
    cv2.imwrite(str(path), image)
    detector = HybridPanelDetector(_FailBase(), aspect_ratio=3.0)
    boxes = detector.detect(str(path), min_height=20)
    assert len(boxes) == 3


def test_yolox_tiling_offsets_tall_strips(tmp_path, monkeypatch):
    import onnxruntime
    model = tmp_path / "panel.onnx"
    model.write_bytes(b"not-a-real-model")
    image = tmp_path / "strip.jpg"
    _write_page(image, width=200, height=1000)

    class FakeSession:
        def __init__(self, *args, **kwargs):
            pass

        def get_inputs(self):
            return [type("Input", (), {"name": "images"})()]

        def run(self, output_names, feed):
            return [np.array([[[100, 100, 50, 100, 0.9, 0.9]]], dtype=np.float32)]

    monkeypatch.setattr(onnxruntime, "InferenceSession", FakeSession)
    detector = YOLOXOnnxDetector(
        str(model), input_size=640, score_threshold=0.3,
        tile_height=200, tile_overlap=40, tile_aspect_ratio=3.0)
    boxes = detector.detect(str(image), min_height=20)
    assert len(boxes) >= 3
    assert len({box.y for box in boxes}) > 1


def test_yolox_onnx_detector_with_fake_session(tmp_path, monkeypatch):
    import onnxruntime
    model = tmp_path / "panel.onnx"
    model.write_bytes(b"not-a-real-model")
    image = tmp_path / "page.jpg"
    _write_page(image, width=640, height=480)

    class FakeSession:
        def __init__(self, *args, **kwargs):
            pass

        def get_inputs(self):
            return [type("Input", (), {"name": "images"})()]

        def run(self, output_names, feed):
            return [np.array([[[320, 240, 200, 200, 0.9, 0.9]]], dtype=np.float32)]

    monkeypatch.setattr(onnxruntime, "InferenceSession", FakeSession)
    detector = YOLOXOnnxDetector(str(model), input_size=640, score_threshold=0.3)
    boxes = detector.detect(str(image), min_height=50)
    assert len(boxes) == 1
    assert boxes[0].confidence > 0.8


def test_yolox_backend_requires_model(tmp_path):
    try:
        get_panel_detector({"panel_backend": "yolox"})
    except ValueError as exc:
        assert "panel_model_path" in str(exc)
    else:
        raise AssertionError("Expected a ValueError")
