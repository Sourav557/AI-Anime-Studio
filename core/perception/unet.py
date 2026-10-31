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
        self.session = ort.InferenceSession(
            model_path, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = input_size
        self.threshold = threshold
        self.min_area = min_area

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Failed to read image {image_path}")
        original_h, original_w = image.shape[:2]
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(
            rgb, (self.input_size, self.input_size), interpolation=cv2.INTER_AREA)
        tensor = (resized.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        logits = self.session.run(None, {self.input_name: tensor})[0]
        if logits.ndim == 4:
            logits = logits[0, 0]
        probs = 1.0 / (1.0 + np.exp(-logits))
        mask = (probs >= self.threshold).astype(np.uint8) * 255
        mask = cv2.resize(
            mask, (original_w, original_h), interpolation=cv2.INTER_NEAREST)
        boxes = []
        for x, y, w, h in mask_to_boxes(
                mask, min_area=self.min_area, min_width=20, min_height=min_height):
            region = probs[
                int(y * self.input_size / original_h):
                int((y + h) * self.input_size / original_h),
                int(x * self.input_size / original_w):
                int((x + w) * self.input_size / original_w)]
            confidence = float(region.mean()) if region.size else self.threshold
            boxes.append(PanelBox(x, y, w, h, confidence))
        return boxes
