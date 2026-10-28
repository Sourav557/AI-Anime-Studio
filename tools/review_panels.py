r"""Minimal desktop panel-box reviewer for webtoon correction.

Usage:
    python tools/review_panels.py \
      --coco E:\datasets\webtoon_candidates\annotations\instances_all.json \
      --images E:\datasets\webtoon_candidates\images \
      --output E:\datasets\webtoon_corrected.json
"""
import argparse
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QGraphicsRectItem, QGraphicsScene,
    QGraphicsView, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QVBoxLayout, QWidget,
)


class BoxItem(QGraphicsRectItem):
    def __init__(self, rect: QRectF):
        super().__init__(rect)
        self.setPen(QPen(QColor("#36d399"), 3))
        self.setBrush(QBrush(QColor(54, 211, 153, 35)))
        self.setFlags(
            QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable
        )


class ReviewView(QGraphicsView):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.draw_mode = False
        self.start = None
        self.temp = None
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

    def mousePressEvent(self, event):
        if self.draw_mode and event.button() == Qt.MouseButton.LeftButton:
            self.start = self.mapToScene(event.position().toPoint())
            self.temp = self.scene().addRect(
                QRectF(self.start, self.start), QPen(QColor("#fbbf24"), 2))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.draw_mode and self.start is not None and self.temp is not None:
            current = self.mapToScene(event.position().toPoint())
            self.temp.setRect(QRectF(self.start, current).normalized())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.draw_mode and self.start is not None and self.temp is not None:
            rect = self.temp.rect().normalized()
            self.scene().removeItem(self.temp)
            self.temp = None
            self.start = None
            if rect.width() >= 8 and rect.height() >= 8:
                self.window.add_box(rect)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)


class ReviewWindow(QMainWindow):
    def __init__(self, coco_path: str, images_dir: str, output_path: str):
        super().__init__()
        self.setWindowTitle("Panel Box Reviewer")
        self.resize(1100, 900)
        self.output_path = output_path
        self.images_dir = Path(images_dir)
        with open(coco_path, "r", encoding="utf-8") as handle:
            self.coco = json.load(handle)
        self.images = self.coco["images"]
        self.boxes = {image["id"]: [] for image in self.images}
        for annotation in self.coco.get("annotations", []):
            x, y, w, h = annotation["bbox"]
            self.boxes.setdefault(annotation["image_id"], []).append(
                QRectF(float(x), float(y), float(w), float(h)))
        self.index = 0
        self.scene = QGraphicsScene(self)
        self.view = ReviewView(self)
        self.view.setScene(self.scene)
        self.label = QLabel()
        self.count = QLabel()
        toolbar = QHBoxLayout()
        self.prev_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        self.draw_button = QPushButton("Draw Box (D)")
        self.draw_button.setCheckable(True)
        self.delete_button = QPushButton("Delete Selected (Del)")
        self.save_button = QPushButton("Save Corrections (S)")
        toolbar.addWidget(self.prev_button)
        toolbar.addWidget(self.next_button)
        toolbar.addWidget(self.draw_button)
        toolbar.addWidget(self.delete_button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.count)
        toolbar.addWidget(self.save_button)
        layout = QVBoxLayout()
        layout.addLayout(toolbar)
        layout.addWidget(self.label)
        layout.addWidget(self.view, 1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.prev_button.clicked.connect(self.previous)
        self.next_button.clicked.connect(self.next)
        self.draw_button.toggled.connect(self.set_draw_mode)
        self.delete_button.clicked.connect(self.delete_selected)
        self.save_button.clicked.connect(self.save)
        self.load_page()

    def set_draw_mode(self, enabled: bool):
        self.view.draw_mode = enabled
        self.draw_button.setText("Drawing…" if enabled else "Draw Box (D)")

    def store_current(self):
        if 0 <= self.index < len(self.images):
            image_id = self.images[self.index]["id"]
            self.boxes[image_id] = [
                item.mapRectToScene(item.rect()).normalized()
                for item in self.scene.items()
                if isinstance(item, BoxItem)
            ]

    def load_page(self):
        if not self.images:
            return
        self.index = max(0, min(self.index, len(self.images) - 1))
        self.scene.clear()
        image = self.images[self.index]
        path = self.images_dir / image["file_name"]
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            QMessageBox.critical(self, "Image error", f"Could not load {path}")
            return
        self.scene.addPixmap(pixmap)
        self.scene.setSceneRect(QRectF(0, 0, pixmap.width(), pixmap.height()))
        for rect in self.boxes.get(image["id"], []):
            self.scene.addItem(BoxItem(rect))
        self.label.setText(
            f"{self.index + 1}/{len(self.images)}  •  {image['file_name']}  •  "
            f"{pixmap.width()}×{pixmap.height()}")
        self.count.setText(f"{len(self.boxes.get(image['id'], []))} boxes")
        self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def add_box(self, rect: QRectF):
        scene_rect = self.scene.sceneRect()
        clipped = rect.intersected(scene_rect)
        if clipped.width() < 8 or clipped.height() < 8:
            return
        self.scene.addItem(BoxItem(clipped))
        self.store_current()
        self.load_page()

    def delete_selected(self):
        for item in list(self.scene.selectedItems()):
            if isinstance(item, BoxItem):
                self.scene.removeItem(item)
        self.store_current()
        self.load_page()

    def previous(self):
        self.store_current()
        self.index -= 1
        self.load_page()

    def next(self):
        self.store_current()
        self.index += 1
        self.load_page()

    def save(self):
        self.store_current()
        categories = self.coco.get("categories") or [
            {"id": 1, "name": "panel", "supercategory": "panel"}]
        output = {
            "info": {"description": "human-corrected webtoon panels"},
            "licenses": self.coco.get("licenses", []),
            "images": self.images,
            "annotations": [],
            "categories": categories,
        }
        annotation_id = 1
        for image in self.images:
            for rect in self.boxes.get(image["id"], []):
                output["annotations"].append({
                    "id": annotation_id,
                    "image_id": image["id"],
                    "category_id": 1,
                    "bbox": [round(rect.x(), 2), round(rect.y(), 2),
                             round(rect.width(), 2), round(rect.height(), 2)],
                    "area": round(rect.width() * rect.height(), 2),
                    "iscrowd": 0,
                    "source": "human",
                })
                annotation_id += 1
        Path(self.output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.output_path).write_text(
            json.dumps(output, indent=2), encoding="utf-8")
        QMessageBox.information(self, "Saved", f"Saved {annotation_id - 1} boxes to\n{self.output_path}")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_D:
            self.draw_button.setChecked(not self.draw_button.isChecked())
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
        elif event.key() == Qt.Key.Key_S:
            self.save()
        elif event.key() == Qt.Key.Key_Left:
            self.previous()
        elif event.key() == Qt.Key.Key_Right:
            self.next()
        else:
            super().keyPressEvent(event)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coco", required=True)
    parser.add_argument("--images", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    app = QApplication(sys.argv)
    window = ReviewWindow(args.coco, args.images, args.output)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
