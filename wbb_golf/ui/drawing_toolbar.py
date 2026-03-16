"""Drawing toolbar for telestration annotation tools."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QPushButton, QButtonGroup, QFrame,
)
from PySide6.QtCore import Signal, Qt, QSize
from PySide6.QtGui import QColor, QPainter

from wbb_golf.camera.annotations import DrawTool
from wbb_golf.ui import theme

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

    tool_changed = Signal(object)   # DrawTool or None
    color_changed = Signal(str)     # hex color
    undo_clicked = Signal()
    clear_clicked = Signal()
    trail_toggled = Signal(bool)
    clear_trail_clicked = Signal()
    skeleton_toggled = Signal(bool)
    com_toggled = Signal(bool)
    angles_toggled = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(28)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(3)

        def _btn_style():
            t = theme.current_theme()
            return (
                f"QPushButton {{"
                f"  padding: 2px 6px; font-size: 10px; border: none;"
                f"  background: transparent; color: {t['text_secondary']}; border-radius: 3px;"
                f"}}"
                f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
                f"QPushButton:checked {{ background: {t['button_active']}; color: {t['text']}; }}"
            )
        btn_style = _btn_style()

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
        self._sep1 = QFrame()
        self._sep1.setFrameShape(QFrame.VLine)
        self._sep1.setFixedWidth(1)
        layout.addWidget(self._sep1)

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
        self._sep2 = QFrame()
        self._sep2.setFrameShape(QFrame.VLine)
        self._sep2.setFixedWidth(1)
        layout.addWidget(self._sep2)

        # Action buttons
        self._undo_btn = QPushButton("Undo")
        self._undo_btn.setCursor(Qt.PointingHandCursor)
        self._undo_btn.setStyleSheet(btn_style)
        self._undo_btn.clicked.connect(self.undo_clicked)
        layout.addWidget(self._undo_btn)

        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setCursor(Qt.PointingHandCursor)
        self._clear_btn.setStyleSheet(btn_style)
        self._clear_btn.clicked.connect(self.clear_clicked)
        layout.addWidget(self._clear_btn)

        # Separator
        self._sep3 = QFrame()
        self._sep3.setFrameShape(QFrame.VLine)
        self._sep3.setFixedWidth(1)
        layout.addWidget(self._sep3)

        # Trail toggle (independent of drawing tool group)
        self._trail_btn = QPushButton("Trail")
        self._trail_btn.setCheckable(True)
        self._trail_btn.setCursor(Qt.PointingHandCursor)
        self._trail_btn.setStyleSheet(btn_style)
        self._trail_btn.toggled.connect(self.trail_toggled)
        layout.addWidget(self._trail_btn)

        self._clear_trail_btn = QPushButton("Clear Trail")
        self._clear_trail_btn.setCursor(Qt.PointingHandCursor)
        self._clear_trail_btn.setStyleSheet(btn_style)
        self._clear_trail_btn.clicked.connect(self.clear_trail_clicked)
        layout.addWidget(self._clear_trail_btn)

        # Separator
        self._sep4 = QFrame()
        self._sep4.setFrameShape(QFrame.VLine)
        self._sep4.setFixedWidth(1)
        layout.addWidget(self._sep4)

        # Per-camera overlay toggles: S(keleton), C(OM), A(ngles), T(rail)
        self._skel_btn = QPushButton("S")
        self._skel_btn.setToolTip("Skeleton")
        self._skel_btn.setCheckable(True)
        self._skel_btn.setChecked(True)
        self._skel_btn.setCursor(Qt.PointingHandCursor)
        self._skel_btn.setStyleSheet(btn_style)
        self._skel_btn.toggled.connect(self.skeleton_toggled)
        layout.addWidget(self._skel_btn)

        self._com_btn = QPushButton("C")
        self._com_btn.setToolTip("Center of Mass")
        self._com_btn.setCheckable(True)
        self._com_btn.setChecked(True)
        self._com_btn.setCursor(Qt.PointingHandCursor)
        self._com_btn.setStyleSheet(btn_style)
        self._com_btn.toggled.connect(self.com_toggled)
        layout.addWidget(self._com_btn)

        self._angles_btn = QPushButton("A")
        self._angles_btn.setToolTip("Angles")
        self._angles_btn.setCheckable(True)
        self._angles_btn.setChecked(True)
        self._angles_btn.setCursor(Qt.PointingHandCursor)
        self._angles_btn.setStyleSheet(btn_style)
        self._angles_btn.toggled.connect(self.angles_toggled)
        layout.addWidget(self._angles_btn)

        layout.addStretch()

        self._btn_style_fn = _btn_style
        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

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

    def set_overlay_states(self, skeleton: bool, com: bool, angles: bool, trail: bool) -> None:
        """Set overlay button states without emitting signals."""
        self._skel_btn.blockSignals(True)
        self._skel_btn.setChecked(skeleton)
        self._skel_btn.blockSignals(False)

        self._com_btn.blockSignals(True)
        self._com_btn.setChecked(com)
        self._com_btn.blockSignals(False)

        self._angles_btn.blockSignals(True)
        self._angles_btn.setChecked(angles)
        self._angles_btn.blockSignals(False)

        self._trail_btn.blockSignals(True)
        self._trail_btn.setChecked(trail)
        self._trail_btn.blockSignals(False)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        style = self._btn_style_fn()
        for btn in self._tool_group.buttons():
            btn.setStyleSheet(style)
        self._undo_btn.setStyleSheet(style)
        self._clear_btn.setStyleSheet(style)
        self._trail_btn.setStyleSheet(style)
        self._clear_trail_btn.setStyleSheet(style)
        self._skel_btn.setStyleSheet(style)
        self._com_btn.setStyleSheet(style)
        self._angles_btn.setStyleSheet(style)
        self._sep1.setStyleSheet(f"color: {t['border']};")
        self._sep2.setStyleSheet(f"color: {t['border']};")
        self._sep3.setStyleSheet(f"color: {t['border']};")
        self._sep4.setStyleSheet(f"color: {t['border']};")
