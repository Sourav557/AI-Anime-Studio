"""ArcFace/InsightFace embedding backend for named identity matching."""
from __future__ import annotations
import os
from core.paths import data_dir

from pathlib import Path
from typing import Dict, List

ROOT = Path(os.path.join(data_dir(), "insightface"))


class ArcFaceEmbedder:
    def __init__(self, root: str = str(ROOT)):
        from insightface.app import FaceAnalysis
        self.app = FaceAnalysis(
            name="buffalo_l", root=root,
            providers=["CPUExecutionProvider"])
        self.app.prepare(ctx_id=-1, det_size=(640, 640))

    def embed_frame(self, image) -> List[Dict]:
        rows = []
        for face in self.app.get(image):
            rows.append({
                "bbox": [float(value) for value in face.bbox],
                "score": float(face.det_score),
                "embedding": [float(value) for value in face.embedding],
            })
        return rows

    def embed(self, image_path: str) -> List[Dict]:
        import cv2
        image = cv2.imread(image_path)
        if image is None:
            raise FileNotFoundError(image_path)
        rows = []
        for face in self.app.get(image):
            rows.append({
                "bbox": [float(value) for value in face.bbox],
                "score": float(face.det_score),
                "embedding": [float(value) for value in face.embedding],
            })
        return rows


def load_reference_cast(directory: str) -> Dict[str, List[List[float]]]:
    """Load per-character reference face images: name/*.jpg."""
    root = Path(directory)
    result: Dict[str, List[List[float]]] = {}
    if not root.is_dir():
        return result
    embedder = ArcFaceEmbedder()
    for folder in root.iterdir():
        if not folder.is_dir():
            continue
        vectors = []
        for image in folder.glob("*"):
            if image.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                continue
            faces = embedder.embed(str(image))
            if faces:
                vectors.append(max(faces, key=lambda row: row["score"])["embedding"])
        if vectors:
            result[folder.name] = vectors
    return result
