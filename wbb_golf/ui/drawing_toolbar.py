"""Drawing toolbar for telestration annotation tools."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QPushButton, QButtonGroup, QFrame,
)
from PyQt5.QtCore import pyqtSignal, Qt, QSize
from PyQt5.QtGui import QColor, QPainter

from wbb_golf.camera.annotations import DrawTool

_COLORS = [
    ("#ff0000", "Red"),
    ("#00cc66", "Green"),
    ("#3399ff", "Blue"),
    ("#ffcc00", "Yellow"),
    ("#ffffff", "White"),
]

_TOOL_LABELS = [
    (DrawTool.LINE, "Line"),
    (DrawTool.CIRCLE, "Circle"),
    (DrawTool.FREEHAND, "Draw"),
]


class _ColorButton(QPushButton):
    """Small circular color swatch button."""

    def __init__(self, hex_color: str, parent=None) -> None:
        super().__init__(parent)
        self._color = hex_color
        self.setFixedSize(18, 18)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(hex_color)
        self._update_style()

    def _update_style(self) -> None:
        border = "2px solid white" if self.isChecked() else "1px solid #555"
        self.setStyleSheet(
            f"QPushButton {{ background: {self._color}; border: {border};"
            f"  border-radius: 9px; }}"
        )

    def nextCheckState(self) -> None:
        super().nextCheckState()
        self._update_style()


class DrawingToolbar(QWidget):
    """Horizontal toolbar with drawing tool, color, undo, and clear buttons."""

    tool_changed = pyqtSignal(object)   # DrawTool or None
    color_changed = pyqtSignal(str)     # hex color
    undo_clicked = pyqtSignal()
    clear_clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(28)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(3)

        btn_style = (
            "QPushButton {"
            "  padding: 2px 6px; font-size: 10px; border: none;"
            "  background: transparent; color: #aaa; border-radius: 3px;"
            "}"
            "QPushButton:hover { background: #3a3a5c; color: white; }"
            "QPushButton:checked { background: #4a4a6c; color: white; }"
        )

        # Tool buttons (exclusive, checkable)
        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(False)  # allow deselect
        self._tool_buttons: dict[int, DrawTool] = {}

        for tool, label in _TOOL_LABELS:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(btn_style)
            self._tool_group.addButton(btn)
            self._tool_buttons[self._tool_group.id(btn)] = tool
            layout.addWidget(btn)

        self._tool_group.buttonClicked.connect(self._on_tool_clicked)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setStyleSheet("color: #3a3a5c;")
        sep.setFixedWidth(1)
        layout.addWidget(sep)

        # Color buttons (exclusive)
        self._color_group = QButtonGroup(self)
        self._color_group.setExclusive(True)
        self._color_buttons: dict[int, str] = {}

        for hex_color, name in _COLORS:
            btn = _ColorButton(hex_color)
            self._color_group.addButton(btn)
            self._color_buttons[self._color_group.id(btn)] = hex_color
            layout.addWidget(btn)

        # Default to first color
        first_color_btn = self._color_group.buttons()[0]
        first_color_btn.setChecked(True)
        first_color_btn._update_style()

        self._color_group.buttonClicked.connect(self._on_color_clicked)

        # Separator
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.VLine)
        sep2.setStyleSheet("color: #3a3a5c;")
        sep2.setFixedWidth(1)
        layout.addWidget(sep2)

        # Action buttons
        undo_btn = QPushButton("Undo")
        undo_btn.setCursor(Qt.PointingHandCursor)
        undo_btn.setStyleSheet(btn_style)
        undo_btn.clicked.connect(self.undo_clicked)
        layout.addWidget(undo_btn)

        clear_btn = QPushButton("Clear")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet(btn_style)
        clear_btn.clicked.connect(self.clear_clicked)
        layout.addWidget(clear_btn)

        layout.addStretch()

    def _on_tool_clicked(self, btn) -> None:
        # Exclusive toggle: uncheck other tool buttons
        for b in self._tool_group.buttons():
            if b is not btn:
                b.setChecked(False)

        if btn.isChecked():
            tool_id = self._tool_group.id(btn)
            tool = self._tool_buttons[tool_id]
            self.tool_changed.emit(tool)
        else:
            self.tool_changed.emit(None)

    def _on_color_clicked(self, btn) -> None:
        # Update styles for all color buttons
        for b in self._color_group.buttons():
            b._update_style()
        color_id = self._color_group.id(btn)
        self.color_changed.emit(self._color_buttons[color_id])
