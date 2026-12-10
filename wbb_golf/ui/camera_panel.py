"""Camera control hub panel with overlay sidebar, add button, and transport bar."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
)
from PySide6.QtCore import Qt, Signal

from .overlay_sidebar import OverlaySidebar
from .transport_bar import TransportBar
from .recording_indicator import RecordingIndicator
from . import theme


class CameraPanel(QWidget):
    """Camera control hub dock panel.

    Always exists in the dock layout.  Contains the overlay sidebar,
    "+ Add Camera" button, transport bar, and recording indicator.
    Cameras themselves live in their own dock widgets.
    """

    camera_add_requested = Signal()
    exit_review_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Body: sidebar + placeholder area
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self._sidebar = OverlaySidebar()
        body.addWidget(self._sidebar)

        # Placeholder shown in the camera hub
        self._placeholder = QWidget()
        ph_layout = QVBoxLayout(self._placeholder)
        ph_layout.setAlignment(Qt.AlignCenter)
        self._placeholder_label = QLabel("Camera controls")
        self._placeholder_label.setWordWrap(True)
        self._placeholder_label.setAlignment(Qt.AlignCenter)
        ph_layout.addWidget(self._placeholder_label, alignment=Qt.AlignCenter)
        body.addWidget(self._placeholder, stretch=1)

        root.addLayout(body, stretch=1)

        # Always-visible "+ Add Camera" button at the bottom
        self._add_btn = QPushButton("+ Add Camera")
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.clicked.connect(self.camera_add_requested)
        root.addWidget(self._add_btn)

        # Recording indicator (floating overlay)
        self._rec_indicator = RecordingIndicator(self)

        # Transport bar (hidden in live mode)
        self._transport = TransportBar()
        self._transport.hide()
        self._transport.exit_review_clicked.connect(self.exit_review_requested)
        root.addWidget(self._transport)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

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

    def apply_theme(self) -> None:
        t = theme.current_theme()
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
