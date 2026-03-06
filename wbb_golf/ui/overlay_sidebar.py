"""Vertical sidebar with eye-icon toggle buttons for overlay layers."""

from __future__ import annotations

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel
from PyQt5.QtCore import Qt, pyqtSignal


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
        icon = "O" if self.isChecked() else "-"
        self.setText(f"{icon}  {self._label}")
        if self.isChecked():
            self.setStyleSheet(
                "QPushButton {"
                "  text-align: left; padding: 2px 4px; font-size: 10px;"
                "  background: #3a3a5c; color: white; border: none; border-radius: 3px;"
                "}"
                "QPushButton:hover { background: #4a4a6c; }"
            )
        else:
            self.setStyleSheet(
                "QPushButton {"
                "  text-align: left; padding: 2px 4px; font-size: 10px;"
                "  background: transparent; color: #666; border: none; border-radius: 3px;"
                "}"
                "QPushButton:hover { background: #2a2a4a; }"
            )


class OverlaySidebar(QWidget):
    """40 px fixed-width vertical sidebar with overlay layer toggles."""

    skeleton_toggled = pyqtSignal(bool)
    com_toggled = pyqtSignal(bool)
    angles_toggled = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(90)
        self.setStyleSheet(
            "OverlaySidebar {"
            "  background: #1e1e3a;"
            "  border-right: 1px solid #3a3a5c;"
            "}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 6, 4, 6)
        layout.setSpacing(4)

        header = QLabel("Layers")
        header.setStyleSheet(
            "font-size: 10px; color: #888; border: none; background: transparent;"
        )
        header.setAlignment(Qt.AlignCenter)
        layout.addWidget(header)

        self._skeleton_btn = _ToggleButton("Skeleton")
        self._skeleton_btn.toggled.connect(self.skeleton_toggled)
        layout.addWidget(self._skeleton_btn)

        self._com_btn = _ToggleButton("COM")
        self._com_btn.toggled.connect(self.com_toggled)
        layout.addWidget(self._com_btn)

        self._angles_btn = _ToggleButton("Angles")
        self._angles_btn.toggled.connect(self.angles_toggled)
        layout.addWidget(self._angles_btn)

        layout.addStretch()
