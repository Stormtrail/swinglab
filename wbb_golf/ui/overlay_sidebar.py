"""Vertical sidebar with eye-icon toggle buttons for overlay layers."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QScrollArea, QFrame, QLayout
from PySide6.QtCore import Qt, Signal

from . import theme


class _ToggleButton(QPushButton):
    """Checkable button that shows 'O' when active and '-' when hidden."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self.setCheckable(True)
        self.setChecked(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(28)
        self._update_style()
        self.toggled.connect(lambda _: self._update_style())

    def _update_style(self) -> None:
        t = theme.current_theme()
        icon = "O" if self.isChecked() else "-"
        self.setText(f"{icon}  {self._label}")
        if self.isChecked():
            self.setStyleSheet(
                f"QPushButton {{"
                f"  text-align: left; padding: 2px 4px; font-size: 10px;"
                f"  background: {t['button_bg']}; color: {t['text']}; border: none; border-radius: 3px;"
                f"}}"
                f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            )
        else:
            self.setStyleSheet(
                f"QPushButton {{"
                f"  text-align: left; padding: 2px 4px; font-size: 10px;"
                f"  background: transparent; color: {t['text_muted']}; border: none; border-radius: 3px;"
                f"}}"
                f"QPushButton:hover {{ background: {t['surface']}; }}"
            )


class OverlaySidebar(QWidget):
    """40 px fixed-width vertical sidebar with overlay layer toggles."""

    skeleton_toggled = Signal(bool)
    com_toggled = Signal(bool)
    angles_toggled = Signal(bool)
    trail_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(108)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        contents = QWidget()
        scroll.setWidget(contents)
        layout = QVBoxLayout(contents)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(4, 6, 4, 6)
        layout.setSpacing(4)

        self._header = QLabel("Layers")
        self._header.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._header)

        self._skeleton_btn = _ToggleButton("Skeleton")
        self._skeleton_btn.toggled.connect(self.skeleton_toggled)
        layout.addWidget(self._skeleton_btn)

        self._com_btn = _ToggleButton("COM")
        self._com_btn.toggled.connect(self.com_toggled)
        layout.addWidget(self._com_btn)

        self._angles_btn = _ToggleButton("Angles")
        self._angles_btn.toggled.connect(self.angles_toggled)
        layout.addWidget(self._angles_btn)

        self._trail_btn = _ToggleButton("Trail")
        self._trail_btn.setChecked(False)
        self._trail_btn.toggled.connect(self.trail_toggled)
        layout.addWidget(self._trail_btn)

        layout.addStretch()

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setPalette(theme.widget_palette())
        self.setStyleSheet(
            f"OverlaySidebar {{"
            f"  background: {t['sidebar_bg']};"
            f"  border-right: 1px solid {t['border']};"
            f"}}"
        )
        self._header.setStyleSheet(
            f"font-size: 10px; color: {t['text_muted']}; border: none; background: transparent;"
        )
        self._skeleton_btn._update_style()
        self._com_btn._update_style()
        self._angles_btn._update_style()
        self._trail_btn._update_style()
