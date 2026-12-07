"""ONNX panel segmentation backend using a binary U-Net mask."""
import os
from typing import List, Optional

import cv2
import numpy as np
import onnxruntime as ort

from core.perception.panels import PanelBox
from core.perception.segmentation import mask_to_boxes


class UNetOnnxDetector:
    def __init__(
        self,
        model_path: str,
        input_size: int = 160,
        threshold: float = 0.5,
        min_area: int = 256,
    ):
        if not os.path.exists(model_path):
            raise FileNotFoundError(model_path)
        from core.ai.hardware import onnx_providers
        self.session = ort.InferenceSession(
            model_path,
            providers=onnx_providers("auto") or ["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = input_size
        self.threshold = threshold
        self.min_area = min_area

    def _predict_mask(self, rgb: np.ndarray) -> np.ndarray:
        resized = cv2.resize(
            rgb, (self.input_size, self.input_size), interpolation=cv2.INTER_AREA)
        tensor = (resized.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        logits = self.session.run(None, {self.input_name: tensor})[0]
        if logits.ndim == 4:
            logits = logits[0, 0]
        probs = 1.0 / (1.0 + np.exp(-logits))
        return (probs >= self.threshold).astype(np.uint8) * 255

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Failed to read image {image_path}")
        height, width = image.shape[:2]
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        mask = np.zeros((height, width), dtype=np.uint8)
        if height / max(1, width) > 2.2:
            tile_h = max(self.input_size, int(width * 1.15))
            overlap = max(16, tile_h // 5)
            step = max(1, tile_h - overlap)
            for top in range(0, height, step):
                bottom = min(height, top + tile_h)
                tile = rgb[top:bottom]
                tile_mask = self._predict_mask(tile)
                tile_mask = cv2.resize(
                    tile_mask, (width, bottom - top),
                    interpolation=cv2.INTER_NEAREST)
                mask[top:bottom] = np.maximum(mask[top:bottom], tile_mask)
                if bottom >= height:
                    break
        else:
            mask = self._predict_mask(rgb)
            mask = cv2.resize(
                mask, (width, height), interpolation=cv2.INTER_NEAREST)
        boxes = []
        for x, y, w, h in mask_to_boxes(
                mask, min_area=self.min_area, min_width=20,
                min_height=min_height):
            boxes.append(PanelBox(x, y, w, h, self.threshold))
        return boxes
