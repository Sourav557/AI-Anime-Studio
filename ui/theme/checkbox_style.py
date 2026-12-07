"""Painted checkbox/radio indicators for the dark and light themes."""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QProxyStyle, QStyle

from ui.theme.tokens import TOKENS


class CheckStyle(QProxyStyle):
    def __init__(self, base=None, theme="dark"):
        super().__init__(base)
        self.theme_name = theme

    def set_theme(self, theme: str):
        self.theme_name = theme

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PE_IndicatorCheckBox:
            self._draw_check(option, painter)
            return
        super().drawPrimitive(element, option, painter, widget)

    def _draw_check(self, option, painter):
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        rect = option.rect.adjusted(1, 1, -1, -1)
        checked = bool(option.state & QStyle.State_On)
        enabled = bool(option.state & QStyle.State_Enabled)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(t["accent"] if checked else t["border"]),
                            1.2))
        painter.setBrush(QColor(t["accent"] if checked else t["panel"]))
        painter.drawRoundedRect(rect, 3, 3)
        if checked:
            pen = QPen(QColor("#FFFFFF"), 1.8)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            x, y, w, h = (rect.x(), rect.y(), rect.width(),
                          rect.height())
            painter.drawLine(
                QPointF(x + w * 0.23, y + h * 0.52),
                QPointF(x + w * 0.43, y + h * 0.72))
            painter.drawLine(
                QPointF(x + w * 0.43, y + h * 0.72),
                QPointF(x + w * 0.78, y + h * 0.30))
        if not enabled:
            painter.setOpacity(0.4)
        painter.restore()
