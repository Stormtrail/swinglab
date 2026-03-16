"""Always-present camera panel with overlay sidebar, splitter, and transport bar."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QPushButton, QLabel,
)
from PySide6.QtCore import Qt, Signal

from .camera_tab import CameraTabWidget
from .overlay_sidebar import OverlaySidebar
from .transport_bar import TransportBar
from .recording_indicator import RecordingIndicator
from . import theme


class CameraPanel(QWidget):
    """Dedicated camera dock panel replacing DualCameraView.

    Always exists in the dock layout.  Shows a placeholder when no cameras
    are connected; shows a horizontal splitter of 1-N cameras otherwise.
    """

    camera_add_requested = Signal()
    exit_review_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._cameras: dict[str, CameraTabWidget] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Body: sidebar + camera area
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self._sidebar = OverlaySidebar()
        body.addWidget(self._sidebar)

        # Container that swaps between placeholder and splitter
        self._camera_area = QWidget()
        self._camera_area_layout = QVBoxLayout(self._camera_area)
        self._camera_area_layout.setContentsMargins(0, 0, 0, 0)
        self._camera_area_layout.setSpacing(0)

        # Splitter for 1-N cameras (hidden when empty)
        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setHandleWidth(3)
        self._splitter.hide()
        self._camera_area_layout.addWidget(self._splitter)

        # Placeholder shown when no cameras connected
        self._placeholder = QWidget()
        ph_layout = QVBoxLayout(self._placeholder)
        ph_layout.setAlignment(Qt.AlignCenter)
        self._placeholder_label = QLabel("No cameras connected")
        ph_layout.addWidget(self._placeholder_label, alignment=Qt.AlignCenter)
        self._camera_area_layout.addWidget(self._placeholder)

        # Always-visible "+ Add Camera" button at the bottom
        self._add_btn = QPushButton("+ Add Camera")
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.clicked.connect(self.camera_add_requested)
        root.addWidget(self._add_btn)

        body.addWidget(self._camera_area, stretch=1)
        root.addLayout(body, stretch=1)

        # Recording indicator (floating overlay)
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
        # Show splitter, hide placeholder
        self._splitter.show()
        self._placeholder.hide()

    def remove_camera(self, camera_id: str) -> CameraTabWidget | None:
        """Remove (but do not delete) a camera widget.  Returns it or None."""
        widget = self._cameras.pop(camera_id, None)
        if widget is not None:
            widget.setParent(None)
        # If no cameras left, show placeholder
        if not self._cameras:
            self._splitter.hide()
            self._placeholder.show()
        return widget

    @property
    def camera_ids(self) -> list[str]:
        return list(self._cameras)

    @property
    def cameras(self) -> dict[str, CameraTabWidget]:
        return dict(self._cameras)

    @property
    def transport(self) -> TransportBar:
        return self._transport

    @property
    def sidebar(self) -> OverlaySidebar:
        return self._sidebar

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
        self._placeholder.setStyleSheet(f"background: {t['panel_bg']};")
        self._placeholder_label.setStyleSheet(f"color: {t['text_muted']}; font-size: 12px;")
        self._add_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']}; border: none;"
            f" padding: 8px 20px; border-radius: 4px; font-size: 12px; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )

    # -- layout override for floating indicator --------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rec_indicator.move(100, 8)
