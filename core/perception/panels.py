"""Panel detection interface and confidence-scored OpenCV gutter detector."""
import json
import logging
import os
import shlex
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Protocol, Tuple

import cv2
import numpy as np

from core.perception.calibration import ConfidenceCalibrator

logger = logging.getLogger(__name__)


@dataclass
class PanelBox:
    x: int
    y: int
    width: int
    height: int
    confidence: float

    def to_dict(self):
        return {
            "x": self.x, "y": self.y, "width": self.width,
            "height": self.height, "confidence": self.confidence,
        }


class PanelDetector(Protocol):
    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        ...


class OpenCVGutterDetector:
    """Whitespace-backed panel detector; the deterministic fallback backend."""

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        img = cv2.imread(image_path)
        if img is None:
            raise ValueError(f"Could not read image (corrupt or unsupported format): {image_path}")
        height, width, _ = img.shape
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        row_means = gray.mean(axis=1)
        whitespace = row_means > 235
        boxes: List[PanelBox] = []
        start = None
        for y, is_gap in enumerate(whitespace):
            if not is_gap and start is None:
                start = y
            elif is_gap and start is not None:
                end = y
                if end - start >= min_height:
                    top_gap = start == 0 or bool(whitespace[max(0, start - 3):start].any())
                    bottom_gap = end == height or bool(whitespace[end:min(height, end + 3)].any())
                    confidence = 0.92 if top_gap and bottom_gap else 0.72
                    boxes.append(PanelBox(0, start, width, end - start, confidence))
                start = None
        if start is not None:
            end = height
            if end - start >= min_height:
                boxes.append(PanelBox(0, start, width, end - start, 0.7))
        if not boxes:
            boxes = [PanelBox(0, 0, width, height, 0.35)]
        return boxes


class CommandPanelDetector:
    """Run a local YOLOX/SAM2 wrapper that emits JSON panel boxes."""

    def __init__(self, command: str):
        self.command = command

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        argv = shlex.split(self.command) + [image_path]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise RuntimeError(f"Could not run panel detector: {exc}") from exc
        if result.returncode != 0:
            raise RuntimeError(
                f"Panel detector failed ({result.returncode}): {result.stderr.strip()}")
        try:
            payload = json.loads(result.stdout)
            return [PanelBox(
                int(row["x"]), int(row["y"]), int(row["width"]),
                int(row["height"]), float(row.get("confidence", 0.5)))
                for row in payload["panels"]]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                "Panel detector must print JSON like "
                '{"panels":[{"x":0,"y":0,"width":100,"height":200,"confidence":0.9}]}'
            ) from exc


class YOLOXOnnxDetector:
    """YOLOX ONNX panel detector.

    Expected model output is a decoded (1, N, 5 + classes) tensor with
    xywh, objectness, and class scores. Export YOLOX with decode_in_inference=True.
    """

    def __init__(
        self,
        model_path: str,
        input_size: int = 640,
        score_threshold: float = 0.3,
        nms_threshold: float = 0.45,
        tile_height: int = 1280,
        tile_overlap: int = 160,
        tile_aspect_ratio: float = 3.0,
    ):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"YOLOX ONNX model not found: {model_path}")
        import onnxruntime as ort
        from core.ai.hardware import onnx_providers
        providers = onnx_providers("auto") or ["CPUExecutionProvider"]
        self.session = ort.InferenceSession(model_path, providers=providers)
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = input_size
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.tile_height = tile_height
        self.tile_overlap = tile_overlap
        self.tile_aspect_ratio = tile_aspect_ratio

    @staticmethod
    def _letterbox(image, size):
        height, width = image.shape[:2]
        ratio = min(size / height, size / width)
        new_w, new_h = int(round(width * ratio)), int(round(height * ratio))
        resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        dx, dy = (size - new_w) // 2, (size - new_h) // 2
        canvas[dy:dy + new_h, dx:dx + new_w] = resized
        return canvas, ratio, dx, dy

    @staticmethod
    def _nms(boxes, scores, threshold):
        order = scores.argsort()[::-1]
        keep = []
        while order.size:
            index = order[0]
            keep.append(index)
            if order.size == 1:
                break
            rest = order[1:]
            xx1 = np.maximum(boxes[index, 0], boxes[rest, 0])
            yy1 = np.maximum(boxes[index, 1], boxes[rest, 1])
            xx2 = np.minimum(boxes[index, 2], boxes[rest, 2])
            yy2 = np.minimum(boxes[index, 3], boxes[rest, 3])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            area1 = (boxes[index, 2] - boxes[index, 0]) * (boxes[index, 3] - boxes[index, 1])
            area2 = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
            iou = inter / np.maximum(area1 + area2 - inter, 1e-9)
            order = rest[iou <= threshold]
        return np.array(keep, dtype=np.int64)

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not read image (corrupt or unsupported format): {image_path}")
        height, width = image.shape[:2]
        is_tall_strip = width > 0 and height / width > self.tile_aspect_ratio
        if (self.tile_height <= 0 or height <= self.tile_height * 1.2
                or not is_tall_strip):
            return self._detect_image(image, min_height=min_height)
        step = max(1, self.tile_height - self.tile_overlap)
        collected: List[PanelBox] = []
        for top in range(0, height, step):
            bottom = min(height, top + self.tile_height)
            tile = image[top:bottom]
            for box in self._detect_image(tile, min_height=min_height):
                box.y += top
                collected.append(box)
            if bottom >= height:
                break
        return self._merge_boxes(collected)

    def _merge_boxes(self, boxes: List[PanelBox]) -> List[PanelBox]:
        if len(boxes) < 2:
            return boxes
        xyxy = np.array([
            [box.x, box.y, box.x + box.width, box.y + box.height]
            for box in boxes
        ], dtype=np.float32)
        scores = np.array([box.confidence for box in boxes], dtype=np.float32)
        keep = self._nms(xyxy, scores, self.nms_threshold)
        return [boxes[index] for index in keep]

    def _detect_image(self, image, min_height: int = 100) -> List[PanelBox]:
        canvas, ratio, dx, dy = self._letterbox(image, self.input_size)
        tensor = np.transpose(canvas, (2, 0, 1)).astype(np.float32)[None]
        prediction = self.session.run(None, {self.input_name: tensor})[0]
        if prediction.ndim == 3:
            prediction = prediction[0]
        if prediction.ndim != 2 or prediction.shape[1] < 6:
            raise RuntimeError(
                "Unexpected YOLOX output shape. Export with decode_in_inference=True.")
        boxes = prediction[:, :4]
        scores = prediction[:, 4] * prediction[:, 5:].max(axis=1)
        mask = scores >= self.score_threshold
        boxes, scores = boxes[mask], scores[mask]
        if not len(boxes):
            return []
        # Decoded YOLOX boxes are xywh in letterbox coordinates.
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
        keep = self._nms(xyxy, scores, self.nms_threshold)
        result = []
        image_h, image_w = image.shape[:2]
        for index in keep:
            x1 = (xyxy[index, 0] - dx) / ratio
            y1 = (xyxy[index, 1] - dy) / ratio
            x2 = (xyxy[index, 2] - dx) / ratio
            y2 = (xyxy[index, 3] - dy) / ratio
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2, y2 = min(image_w, int(x2)), min(image_h, int(y2))
            if y2 - y1 >= min_height and x2 > x1:
                result.append(PanelBox(x1, y1, x2 - x1, y2 - y1, float(scores[index])))
        return result


class WebtoonStripDetector:
    """Whitespace-based panel splitter for tall vertical webtoon strips."""

    def __init__(
        self,
        white_threshold: int = 245,
        min_gap: int = 12,
        min_height: int = 40,
        min_width: int = 40,
        content_ratio: float = 0.008,
    ):
        self.white_threshold = white_threshold
        self.min_gap = min_gap
        self.min_height = min_height
        self.min_width = min_width
        self.content_ratio = content_ratio

    @staticmethod
    def _runs(mask, min_gap: int):
        indices = np.flatnonzero(mask)
        if not len(indices):
            return []
        runs = []
        start = previous = int(indices[0])
        for value in indices[1:]:
            value = int(value)
            if value - previous - 1 >= min_gap:
                runs.append((start, previous + 1))
                start = value
            previous = value
        runs.append((start, previous + 1))
        return runs

    @staticmethod
    def _background(gray) -> float:
        # Use the top/bottom margins. Side columns are often inside full-bleed
        # panels and give a misleading black/white background estimate.
        border = np.concatenate([gray[:4, :].ravel(), gray[-4:, :].ravel()])
        return float(np.median(border)) if border.size else 255.0

    @staticmethod
    def _uniform_runs(gray, bg: float, min_gap: int):
        edges = cv2.Canny(gray, 40, 120).mean(axis=1) / 255.0
        medians = np.median(gray, axis=1)
        deviations = np.std(gray, axis=1)
        uniform = (np.abs(medians - bg) < 8) & (deviations < 8) & (edges < 0.004)
        # A row of a black panel on a white page is uniform but is content,
        # not a gutter. Require absence of ink relative to the background.
        dark = (gray < 245).mean(axis=1) > 0.006
        light = (gray > 245).mean(axis=1) > 0.006
        content = dark if bg > 128 else light
        return WebtoonStripDetector._runs(~(uniform & ~content), min_gap)

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not read image (corrupt or unsupported format): {image_path}")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        bg = self._background(gray)
        if bg > 200:
            # Off-white gutters (low-contrast scans) sit below the nominal
            # white point; require content clearly darker than the gutter.
            threshold = self.white_threshold if bg >= 250 else max(60, int(bg) - 10)
            content = gray < threshold
            bands = self._runs(
                content.mean(axis=1) > self.content_ratio, self.min_gap)
        else:
            bands = self._uniform_runs(gray, bg, self.min_gap)
            if not bands:
                content = gray < self.white_threshold
                bands = self._runs(
                    content.mean(axis=1) > self.content_ratio, self.min_gap)
        boxes: List[PanelBox] = []
        for top, bottom in bands:
            if bottom - top < max(self.min_height, min_height):
                continue
            band_gray = gray[top:bottom]
            # Split side-by-side panels using uniform background columns.
            edges = cv2.Canny(band_gray, 40, 120)
            medians = np.median(band_gray, axis=0)
            deviations = np.std(band_gray, axis=0)
            uniform = (np.abs(medians - bg) < 8) & (deviations < 8)
            columns = self._runs(~uniform, self.min_gap)
            if len(columns) <= 1:
                boxes.append(PanelBox(0, top, width, bottom - top, 0.55))
                continue
            for left, right in columns:
                if right - left >= self.min_width:
                    boxes.append(PanelBox(left, top, right - left, bottom - top, 0.5))
        return boxes


class PagePanelSplitter:
    """Whitespace splitter for page-shaped comics and page-like webtoons."""

    def __init__(
        self,
        white_threshold: int = 245,
        min_gap: int = 8,
        min_height: int = 80,
        min_width: int = 80,
        content_ratio: float = 0.012,
    ):
        self.white_threshold = white_threshold
        self.min_gap = min_gap
        self.min_height = min_height
        self.min_width = min_width
        self.content_ratio = content_ratio

    def _effective_threshold(self, gray) -> int:
        """Adapt to off-white/low-contrast scans: gutters are the border tone."""
        border = np.concatenate(
            [gray[:4, :].ravel(), gray[-4:, :].ravel(),
             gray[:, :4].ravel(), gray[:, -4:].ravel()])
        bg = float(np.median(border)) if border.size else 255.0
        if bg >= self.white_threshold:
            return self.white_threshold
        # Gutter tone is below the nominal white point; content must be
        # clearly darker than the gutter to count.
        return max(60, int(bg) - 10)

    def _row_boxes(self, gray, min_height: int, threshold: int = None) -> List[PanelBox]:
        height, width = gray.shape
        content = gray < (threshold or self.white_threshold)
        bands = WebtoonStripDetector._runs(
            content.mean(axis=1) > self.content_ratio, self.min_gap)
        boxes: List[PanelBox] = []
        for top, bottom in bands:
            if bottom - top < max(self.min_height, min_height):
                continue
            columns = WebtoonStripDetector._runs(
                content[top:bottom].mean(axis=0) > self.content_ratio, self.min_gap)
            if len(columns) <= 1:
                boxes.append(PanelBox(0, top, width, bottom - top, 0.5))
                continue
            for left, right in columns:
                if right - left >= self.min_width:
                    boxes.append(PanelBox(left, top, right - left, bottom - top, 0.45))
        return boxes

    def _gutter_boxes(self, gray, min_height: int, threshold: int = None) -> List[PanelBox]:
        height, width = gray.shape
        white = gray >= (threshold or self.white_threshold)
        bands = WebtoonStripDetector._runs(
            ~(white.mean(axis=1) >= 0.97), self.min_gap)
        boxes: List[PanelBox] = []
        for top, bottom in bands:
            if bottom - top < max(self.min_height, min_height):
                continue
            columns = WebtoonStripDetector._runs(
                ~(white[top:bottom].mean(axis=0) >= 0.97), self.min_gap)
            if len(columns) <= 1:
                boxes.append(PanelBox(0, top, width, bottom - top, 0.5))
                continue
            for left, right in columns:
                if right - left >= self.min_width:
                    boxes.append(PanelBox(left, top, right - left, bottom - top, 0.45))
        return boxes

    def _contour_boxes(self, gray, min_height: int, threshold: int = None) -> List[PanelBox]:
        height, width = gray.shape
        mask = cv2.threshold(
            gray, threshold or self.white_threshold, 255,
            cv2.THRESH_BINARY_INV)[1]
        mask = cv2.morphologyEx(
            mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        min_area = width * height * 0.004
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if w < self.min_width or h < max(self.min_height, min_height):
                continue
            if w * h < min_area:
                continue
            boxes.append(PanelBox(x, y, w, h, 0.5))
        return boxes

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not read image (corrupt or unsupported format): {image_path}")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        threshold = self._effective_threshold(gray)
        candidates = [
            self._row_boxes(gray, min_height, threshold),
            self._gutter_boxes(gray, min_height, threshold),
            self._contour_boxes(gray, min_height, threshold),
        ]
        return max(candidates, key=len)


def _iou(a: PanelBox, b: PanelBox) -> float:
    left = max(a.x, b.x)
    top = max(a.y, b.y)
    right = min(a.x + a.width, b.x + b.width)
    bottom = min(a.y + a.height, b.y + b.height)
    inter = max(0, right - left) * max(0, bottom - top)
    union = a.width * a.height + b.width * b.height - inter
    return inter / union if union else 0.0


def _containment(inner: PanelBox, outer: PanelBox) -> float:
    left = max(inner.x, outer.x)
    top = max(inner.y, outer.y)
    right = min(inner.x + inner.width, outer.x + outer.width)
    bottom = min(inner.y + inner.height, outer.y + outer.height)
    inter = max(0, right - left) * max(0, bottom - top)
    area = inner.width * inner.height
    return inter / area if area else 0.0


def fuse_panel_candidates(
    primary: List[PanelBox],
    secondary: List[PanelBox],
) -> List[PanelBox]:
    """Keep primary splitter boxes and add non-overlapping detector boxes."""
    result = list(primary)
    for box in sorted(secondary, key=lambda item: item.confidence, reverse=True):
        if any(_iou(box, kept) > 0.5 or _containment(box, kept) > 0.8 for kept in result):
            continue
        result.append(box)
    # Drop a container box (e.g. a full-width row band from the gutter
    # detector) when two or more split panels inside it cover most of it:
    # keeping both duplicates every panel in that row.
    containers = []
    for box in result:
        children = [
            other for other in result
            if other is not box
            and _containment(other, box) > 0.8
            and other.width * other.height < 0.9 * box.width * box.height
        ]
        covered = sum(c.width * c.height for c in children)
        if len(children) >= 2 and covered > 0.5 * box.width * box.height:
            containers.append(box)
    result = [box for box in result if box not in containers]
    # Drop small boxes contained inside a larger panel (usually bubbles/text).
    result.sort(key=lambda item: item.width * item.height, reverse=True)
    kept: List[PanelBox] = []
    for box in result:
        if any(
            _containment(box, big) > 0.8 and box.width * box.height < 0.35 * big.width * big.height
            for big in kept
        ):
            continue
        kept.append(box)
    return kept


def associate_text_boxes(
    boxes: List[PanelBox],
    width: int,
    height: int,
    gray,
    image,
) -> List[PanelBox]:
    """Attach nearby text boxes to panels; drop unattached text-only boxes."""
    page_area = max(1, width * height)
    panels: List[PanelBox] = []
    texts: List[PanelBox] = []
    for box in boxes:
        crop_gray = gray[box.y:box.y + box.height, box.x:box.x + box.width]
        crop_color = image[box.y:box.y + box.height, box.x:box.x + box.width]
        if looks_like_text_box(crop_gray, crop_color, page_area):
            texts.append(box)
        else:
            panels.append(box)
    for text in texts:
        best_index = None
        best_gap = None
        for index, panel in enumerate(panels):
            if _containment(text, panel) > 0.5:
                best_index, best_gap = index, 0.0
                break
            horizontal = max(
                0,
                min(text.x + text.width, panel.x + panel.width) - max(text.x, panel.x))
            if horizontal < 0.3 * min(text.width, panel.width):
                continue
            gap = max(0, max(text.y - (panel.y + panel.height),
                             panel.y - (text.y + text.height)))
            if best_gap is None or gap < best_gap:
                best_gap, best_index = gap, index
        if best_index is None or best_gap is None or best_gap > 0.12 * height:
            continue
        panel = panels[best_index]
        x1 = min(panel.x, text.x)
        y1 = min(panel.y, text.y)
        x2 = max(panel.x + panel.width, text.x + text.width)
        y2 = max(panel.y + panel.height, text.y + text.height)
        panels[best_index] = PanelBox(
            x1, y1, x2 - x1, y2 - y1, max(panel.confidence, text.confidence))
    return panels


def order_panel_boxes(
    boxes: List[PanelBox],
    right_to_left: bool = False,
) -> List[PanelBox]:
    """Order panels top-to-bottom, then left-to-right (or right-to-left)."""
    remaining = sorted(boxes, key=lambda box: (box.y, box.x))
    ordered: List[PanelBox] = []
    while remaining:
        seed = remaining[0]
        row = []
        rest = []
        seed_bottom = seed.y + seed.height
        for box in remaining:
            overlap = max(0, min(seed_bottom, box.y + box.height) - max(seed.y, box.y))
            if overlap >= 0.35 * min(seed.height, box.height):
                row.append(box)
            else:
                rest.append(box)
        # Within a row, panels in the same column (x nearly equal, e.g. a
        # stacked right column beside a tall left panel) read top-to-bottom,
        # not by tiny x differences.
        row.sort(key=lambda box: box.x, reverse=right_to_left)
        if row:
            widths = sorted(box.width for box in row)
            tolerance = max(30, int(0.25 * widths[len(widths) // 2]))
            grouped: List[PanelBox] = []
            column: List[PanelBox] = []
            for box in row:
                if column and abs(box.x - column[0].x) > tolerance:
                    grouped.extend(sorted(column, key=lambda b: b.y))
                    column = []
                column.append(box)
            grouped.extend(sorted(column, key=lambda b: b.y))
            row = grouped
        ordered.extend(row)
        remaining = rest
    return ordered


class HybridPanelDetector:
    """Use strip segmentation for tall webtoons, page splitting for pages."""

    def __init__(
        self,
        base: PanelDetector,
        strip: Optional[WebtoonStripDetector] = None,
        page: Optional[PagePanelSplitter] = None,
        aspect_ratio: float = 3.0,
        min_strip_boxes: int = 2,
        page_splitter: bool = True,
        drop_text_boxes: bool = True,
        right_to_left: bool = False,
        associate_text: bool = True,
        use_strip: bool = True,
        max_detect_dim: int = 2200,
    ):
        self.base = base
        self.strip = strip or WebtoonStripDetector()
        self.page = page or PagePanelSplitter()
        self.aspect_ratio = aspect_ratio
        self.min_strip_boxes = min_strip_boxes
        self.page_splitter = page_splitter
        self.drop_text_boxes = drop_text_boxes
        self.right_to_left = right_to_left
        self.associate_text = associate_text
        self.use_strip = use_strip
        self.max_detect_dim = max_detect_dim

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(
                f"Could not read image (corrupt or unsupported format): {image_path}")
        height, width = image.shape[:2]
        # Detect on a downscaled copy for very large pages/scans: gutter
        # geometry survives, and a 4000x5600 page drops from seconds of
        # full-res morphology to a fraction of that. Boxes are scaled back.
        if self.max_detect_dim and max(height, width) > self.max_detect_dim:
            return self._detect_downscaled(image, image_path, min_height)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        boxes: List[PanelBox]
        if self.use_strip and width > 0 and height / width > self.aspect_ratio:
            strip_boxes = self.strip.detect(image_path, min_height=min_height)
            boxes = strip_boxes if len(strip_boxes) >= self.min_strip_boxes \
                else self.base.detect(image_path, min_height=min_height)
        elif self.page_splitter:
            page_boxes = self.page.detect(image_path, min_height=min_height)
            detector_boxes = self.base.detect(image_path, min_height=min_height)
            boxes = fuse_panel_candidates(page_boxes, detector_boxes)
        else:
            boxes = self.base.detect(image_path, min_height=min_height)
        if self.associate_text:
            boxes = associate_text_boxes(boxes, width, height, gray, image)
        boxes = clean_panel_boxes(
            boxes, width, height, gray=gray, image=image,
            drop_text_boxes=self.drop_text_boxes)
        return order_panel_boxes(boxes, right_to_left=self.right_to_left)


    def _detect_downscaled(self, image, image_path: str,
                           min_height: int) -> List[PanelBox]:
        import tempfile
        height, width = image.shape[:2]
        scale = self.max_detect_dim / max(height, width)
        small = cv2.resize(
            image, (max(1, int(width * scale)), max(1, int(height * scale))),
            interpolation=cv2.INTER_AREA)
        fd, tmp_path = tempfile.mkstemp(suffix=".png", prefix="panel_detect_")
        os.close(fd)
        try:
            if not cv2.imwrite(tmp_path, small):
                raise RuntimeError("Could not write temporary detection image")
            # Same detector with downscaling disabled to avoid recursion.
            clone = HybridPanelDetector(
                self.base, strip=self.strip, page=self.page,
                aspect_ratio=self.aspect_ratio,
                min_strip_boxes=self.min_strip_boxes,
                page_splitter=self.page_splitter,
                drop_text_boxes=self.drop_text_boxes,
                right_to_left=self.right_to_left,
                associate_text=self.associate_text,
                use_strip=self.use_strip, max_detect_dim=0)
            boxes = clone.detect(
                tmp_path, min_height=max(20, int(min_height * scale)))
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        inv = 1.0 / scale
        return [PanelBox(
            int(box.x * inv), int(box.y * inv),
            int(box.width * inv), int(box.height * inv), box.confidence)
            for box in boxes]


def looks_like_text_box(
    crop_gray,
    crop_color=None,
    page_area: int = 1,
) -> bool:
    """Conservative standalone text/bubble test for small, pale, low-color boxes."""
    if crop_gray is None or crop_gray.size == 0:
        return False
    area_ratio = crop_gray.size / page_area if page_area else 1.0
    if area_ratio > 0.20:
        return False
    edges = cv2.Canny(crop_gray, 40, 120)
    edge_density = float(np.count_nonzero(edges)) / crop_gray.size
    white_fraction = float((crop_gray > 238).mean())
    saturation = 0.0
    if crop_color is not None and crop_color.size:
        saturation = float(cv2.cvtColor(crop_color, cv2.COLOR_BGR2HSV)[:, :, 1].mean())
    return (
        edge_density > 0.012
        and white_fraction > 0.55
        and saturation < 22.0
    )


def looks_like_bubble_box(crop_color) -> bool:
    """True when most of a candidate box is a pale speech-bubble region."""
    if crop_color is None or crop_color.size == 0:
        return False
    from core.perception.dialogue import find_dialogue_mask
    mask = find_dialogue_mask(crop_color)
    if not mask.any():
        return False
    return float((mask > 0).mean()) >= 0.55


def clean_panel_boxes(
    boxes: List[PanelBox],
    width: int,
    height: int,
    gray=None,
    image=None,
    drop_text_boxes: bool = True,
    drop_bubble_boxes: bool = False,
) -> List[PanelBox]:
    """Remove thin, blank, standalone text and optional bubble-only boxes."""
    result = []
    min_h = max(20, int(height * 0.012))
    min_w = max(20, int(width * 0.02))
    page_area = max(1, width * height)
    for box in boxes:
        x, y = max(0, box.x), max(0, box.y)
        w, h = min(box.width, width - x), min(box.height, height - y)
        if w < min_w or h < min_h:
            continue
        if w / width > 0.98 and h / height < 0.03:
            continue
        if gray is not None:
            crop = gray[y:y + h, x:x + w]
            if crop.size:
                std = float(crop.std())
                edges = cv2.Canny(crop, 40, 120)
                edge_density = float(np.count_nonzero(edges)) / crop.size
                non_white = float((crop < 240).mean())
                if non_white < 0.004:
                    continue
                if edge_density < 0.002 or std < 3.0 or (std < 12.0 and edge_density < 0.003):
                    continue
                color_crop = image[y:y + h, x:x + w] if image is not None else None
                if drop_text_boxes and looks_like_text_box(crop, color_crop, page_area):
                    continue
                if drop_bubble_boxes and looks_like_bubble_box(color_crop):
                    continue
        result.append(PanelBox(x, y, w, h, box.confidence))
    if not result and gray is not None:
        edges = cv2.Canny(gray, 40, 120)
        deviation = float(gray.std())
        edge_density = float(np.count_nonzero(edges)) / gray.size
        if deviation > 8.0 or (deviation > 3.0 and edge_density > 0.0002):
            result = [PanelBox(0, 0, width, height, 0.2)]
    return result


class CalibratedPanelDetector:
    def __init__(self, base: PanelDetector, calibrator: ConfidenceCalibrator):
        self.base = base
        self.calibrator = calibrator

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        boxes = self.base.detect(image_path, min_height=min_height)
        for box in boxes:
            box.confidence = self.calibrator.calibrate(box.confidence)
        return boxes


def get_panel_detector(settings: Optional[dict] = None) -> PanelDetector:
    settings = settings or {}
    backend = str(settings.get("panel_backend", "opencv")).lower()
    right_to_left = str(
        settings.get("panel_reading_order", "auto")).lower() \
        in ("rtl", "manga", "right-to-left")
    if backend in ("", "opencv", "gutter"):
        # Default production path: page splitter + webtoon strip + text
        # association + cleaning + reading order around the gutter detector.
        # The bare gutter detector only finds horizontal white bands, so
        # side-by-side panels merged into one row and dark webtoons failed.
        detector: PanelDetector = HybridPanelDetector(
            OpenCVGutterDetector(),
            page_splitter=bool(settings.get("panel_page_splitter", True)),
            drop_text_boxes=bool(settings.get("panel_drop_text_boxes", True)),
            right_to_left=right_to_left,
            associate_text=bool(settings.get("panel_associate_text", True)),
        )
    elif backend == "unet":
        model_path = settings.get("panel_model_path")
        if not model_path or not os.path.exists(model_path):
            raise ValueError("panel_backend=unet requires panel_model_path")
        from core.perception.unet import UNetOnnxDetector
        detector = HybridPanelDetector(
            UNetOnnxDetector(
                model_path,
                input_size=int(settings.get("panel_input_size", 160)),
                threshold=float(settings.get("panel_score_threshold", 0.5)),
            ),
            page_splitter=False, use_strip=False, right_to_left=right_to_left)
    elif backend in ("yolox", "sam2", "learned", "command"):
        model_path = settings.get("panel_model_path")
        command = settings.get("panel_command")
        if backend == "yolox" and model_path and os.path.exists(model_path):
            detector = YOLOXOnnxDetector(
                model_path,
                input_size=int(settings.get("panel_input_size", 640)),
                score_threshold=float(settings.get("panel_score_threshold", 0.3)),
                nms_threshold=float(settings.get("panel_nms_threshold", 0.45)),
                tile_height=int(settings.get("panel_tile_height", 1280)),
                tile_overlap=int(settings.get("panel_tile_overlap", 160)),
                tile_aspect_ratio=float(settings.get("panel_tile_aspect_ratio", 3.0)),
            )
            if settings.get("panel_webtoon_splitter", True):
                detector = HybridPanelDetector(
                    detector,
                    aspect_ratio=float(settings.get("panel_webtoon_aspect_ratio", 3.0)),
                    page_splitter=bool(settings.get("panel_page_splitter", True)),
                    drop_text_boxes=bool(settings.get("panel_drop_text_boxes", True)),
                    right_to_left=right_to_left,
                    associate_text=bool(settings.get("panel_associate_text", True)),
                )
        elif command:
            detector = HybridPanelDetector(
                CommandPanelDetector(command),
                page_splitter=False, use_strip=False,
                right_to_left=right_to_left)
        else:
            raise ValueError(
                f"panel_backend={backend} requires settings['panel_model_path'] "
                "for YOLOX ONNX, or settings['panel_command'] for a local JSON wrapper.")
    else:
        raise ValueError(f"Unknown panel backend: {backend}")
    calibration_path = settings.get("panel_calibration")
    if calibration_path and os.path.exists(calibration_path):
        detector = CalibratedPanelDetector(
            detector, ConfidenceCalibrator.load(calibration_path))
    return detector


def crop_panels(image_path: str, output_dir: str, boxes: List[PanelBox]) -> List[str]:
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Could not read image (corrupt or unsupported format): {image_path}")
    os.makedirs(output_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(image_path))[0]
    paths = []
    for index, box in enumerate(boxes, start=1):
        crop = img[box.y:box.y + box.height, box.x:box.x + box.width]
        out_path = os.path.join(output_dir, f"{base}_panel_{index}.jpg")
        if not cv2.imwrite(out_path, crop):
            raise RuntimeError(f"Could not write panel crop: {out_path}")
        paths.append(out_path)
    return paths


def detect_and_crop(
    image_path: str,
    output_dir: str,
    min_height: int = 100,
    detector: Optional[PanelDetector] = None,
) -> Tuple[List[str], List[PanelBox]]:
    boxes = (detector or OpenCVGutterDetector()).detect(image_path, min_height=min_height)
    return crop_panels(image_path, output_dir, boxes), boxes
