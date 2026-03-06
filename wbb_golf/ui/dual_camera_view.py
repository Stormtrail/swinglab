"""Dual (or single) camera side-by-side view with overlay sidebar, REC indicator, and transport bar."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
)
from PyQt5.QtCore import Qt, pyqtSignal

from .camera_tab import CameraTabWidget
from .overlay_sidebar import OverlaySidebar
from .transport_bar import TransportBar
from .recording_indicator import RecordingIndicator
from . import theme


class DualCameraView(QWidget):
    """Composite widget: OverlaySidebar + 1-2 camera splitter + REC indicator + TransportBar."""

    exit_review_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._cameras: dict[str, CameraTabWidget] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Body: sidebar + camera splitter
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self._sidebar = OverlaySidebar()
        body.addWidget(self._sidebar)

        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setHandleWidth(3)
        body.addWidget(self._splitter, stretch=1)

        root.addLayout(body, stretch=1)

        # Recording indicator (overlaid, top-left)
        self._rec_indicator = RecordingIndicator(self)

        # Transport bar (hidden in live mode)
        self._transport = TransportBar()
        self._transport.hide()
        self._transport.exit_review_clicked.connect(self.exit_review_requested)
        root.addWidget(self._transport)

        # Wire sidebar toggles to broadcast to all cameras
        self._sidebar.skeleton_toggled.connect(self._on_skeleton_toggled)
        self._sidebar.com_toggled.connect(self._on_com_toggled)
        self._sidebar.angles_toggled.connect(self._on_angles_toggled)
        self._sidebar.trail_toggled.connect(self._on_trail_toggled)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    # -- camera management ----------------------------------------------------

    def add_camera(self, camera_id: str, widget: CameraTabWidget) -> None:
        """Add a camera widget to the splitter."""
        self._cameras[camera_id] = widget
        self._splitter.addWidget(widget)
        widget.show()
        # Equalise sizes
        count = self._splitter.count()
        if count > 0:
            self._splitter.setSizes([1000] * count)

    def remove_camera(self, camera_id: str) -> CameraTabWidget | None:
        """Remove (but do not delete) a camera widget.  Returns it or None."""
        widget = self._cameras.pop(camera_id, None)
        if widget is not None:
            widget.setParent(None)
        return widget

    @property
    def camera_ids(self) -> list[str]:
        return list(self._cameras)

    @property
    def transport(self) -> TransportBar:
        return self._transport

    # -- recording indicator --------------------------------------------------

    def set_recording(self, active: bool) -> None:
        if active:
            self._rec_indicator.start()
        else:
            self._rec_indicator.stop()

    # -- review mode ----------------------------------------------------------

    def enter_review(self, total_frames: int) -> None:
        self._transport.set_range(total_frames)
        self._transport.show()

    def exit_review(self) -> None:
        self._transport.hide()

    # -- overlay broadcasts ---------------------------------------------------

    def _on_skeleton_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_skeleton_visible(visible)

    def _on_com_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_com_visible(visible)

    def _on_angles_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_angles_visible(visible)

    def _on_trail_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_trail_visible(visible)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self._splitter.setStyleSheet(
            f"QSplitter::handle {{ background: {t['splitter']}; }}"
            f"QSplitter::handle:hover {{ background: {t['splitter_hover']}; }}"
        )

    # -- layout override for floating indicator --------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Position REC indicator at top-left, below sidebar header
        self._rec_indicator.move(100, 8)
