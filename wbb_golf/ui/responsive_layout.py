"""Small, width-aware Qt layouts for compact desktop windows."""

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import QFrame, QLayout, QScrollArea, QVBoxLayout, QWidget


class FlowLayout(QLayout):
    """Lay out controls at their size hints, wrapping rather than clipping."""

    def __init__(self, parent=None, margin: int = 4, spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), True)

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def sizeHint(self):
        return self.minimumSize()

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, False)

    def _arrange(self, rect, measure):
        margins = self.contentsMargins()
        left = rect.x() + margins.left()
        available = max(1, rect.width() - margins.left() - margins.right())
        y = rect.y() + margins.top()
        spacing = self.spacing()
        row = []
        used = height = 0

        def finish_row():
            if not measure:
                for item, x, size in row:
                    item.setGeometry(QRect(left + x, y + (height - size.height()) // 2,
                                           size.width(), size.height()))

        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint().expandedTo(item.minimumSize())
            size.setWidth(min(size.width(), available))
            if item.hasHeightForWidth():
                size.setHeight(max(size.height(), item.heightForWidth(size.width())))
            extra = spacing if row else 0
            if row and used + extra + size.width() > available:
                finish_row()
                y += height + spacing
                row = []
                used = height = extra = 0
            used += extra
            row.append((item, used, size))
            used += size.width()
            height = max(height, size.height())
        if row:
            finish_row()
            y += height
        return y - rect.y() + margins.bottom()


def scrollable_body(dialog_layout):
    """Create a scrollable dialog body; callers keep action buttons outside."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    dialog_layout.addWidget(scroll, stretch=1)
    contents = QWidget()
    layout = QVBoxLayout(contents)
    layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
    layout.setContentsMargins(0, 0, 0, 0)
    scroll.setWidget(contents)
    return layout


def fit_dialog(dialog, width, height):
    """Size the dialog to its screen's available geometry where possible."""
    available = dialog.screen().availableGeometry()
    dialog.resize(max(dialog.minimumWidth(), min(width, available.width() - 24)),
                  max(dialog.minimumHeight(), min(height, available.height() - 48)))
