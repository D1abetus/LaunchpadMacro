"""Widgets shared by the windows."""
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox


class Combo(QComboBox):
    """A drop-down that ignores the mouse wheel, so scrolling can't edit it."""

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)      # the style sheet removes the usual arrow
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#a0a7b1"), 1.6))
        x, y = self.width() - 16, self.height() // 2
        p.drawPolyline([QPoint(x - 4, y - 2), QPoint(x, y + 2), QPoint(x + 4, y - 2)])
