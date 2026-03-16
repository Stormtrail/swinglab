"""Floating window that hosts a single camera feed."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget, QVBoxLayout
from PySide6.QtCore import Qt, Signal

from .camera_tab import CameraTabWidget
from . import theme


class CameraWindow(QWidget):
    """Top-level window for a single camera feed.

    Wraps a CameraTabWidget in its own window so multiple cameras
    can be viewed independently (e.g. on separate monitors).
    """

    closed = Signal(str)  # camera_id

    def __init__(self, camera_id: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._camera_id = camera_id

        self.setWindowFlags(Qt.Window)
        self.setWindowTitle(label)
        self.resize(800, 600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._tab = CameraTabWidget(camera_id=camera_id)
        layout.addWidget(self._tab)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    @property
    def camera_id(self) -> str:
        return self._camera_id

    @property
    def tab(self) -> CameraTabWidget:
        return self._tab

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(f"background: {t['panel_bg']};")

    def closeEvent(self, event) -> None:
        self.closed.emit(self._camera_id)
        super().closeEvent(event)
