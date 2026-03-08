"""Shared blinking REC indicator label."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget, QLabel
from PySide6.QtCore import QTimer


class RecordingIndicator(QLabel):
    """Floating 'REC' label that blinks at 500 ms intervals."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText("  REC")
        self.setStyleSheet(
            "background: rgba(200, 0, 0, 180); color: white;"
            " font-weight: bold; font-size: 12px;"
            " padding: 3px 10px; border-radius: 4px;"
        )
        self.setFixedSize(70, 26)
        self.hide()
        self._visible_state = True
        self._blink_timer = QTimer(self)
        self._blink_timer.timeout.connect(self._blink)

    def start(self) -> None:
        self._visible_state = True
        self.show()
        self._blink_timer.start(500)

    def stop(self) -> None:
        self._blink_timer.stop()
        self.hide()

    def _blink(self) -> None:
        self._visible_state = not self._visible_state
        self.setVisible(self._visible_state)
