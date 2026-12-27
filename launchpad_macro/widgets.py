"""Widgets shared by the windows."""
from PySide6.QtCore import QPoint, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QPushButton, QSizePolicy, QWidget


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


class PageTabs(QWidget):
    """Page buttons that continue on a new row when they don't fit side by side."""
    chosen = Signal(int)
    GAP = 6

    def __init__(self):
        super().__init__()
        self.buttons = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_names(self, names):
        for button in self.buttons:
            button.hide()
            button.deleteLater()
        self.buttons = []
        for i, name in enumerate(names):
            button = QPushButton(name.replace("&", "&&"), self, checkable=True, autoExclusive=True)
            button.clicked.connect(lambda _=False, i=i: self.chosen.emit(i))
            button.show()
            self.buttons.append(button)
        self.arrange()

    def set_current(self, index):
        self.buttons[index].setChecked(True)

    def arrange(self):
        x = y = height = 0
        for button in self.buttons:
            size = button.sizeHint()
            width, height = min(size.width(), self.width()), size.height()
            if x and x + width > self.width():
                x, y = 0, y + height + self.GAP
            button.setGeometry(x, y, width, height)
            x += width + self.GAP
        self.setFixedHeight(y + height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()
