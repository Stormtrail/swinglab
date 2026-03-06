"""Per-camera resolution and FPS settings dialog."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QDialogButtonBox,
)

_RESOLUTIONS = [
    (640, 480),
    (1280, 720),
    (1920, 1080),
]

_FPS_OPTIONS = [15.0, 24.0, 30.0, 60.0]


class CameraSettingsDialog(QDialog):
    """Dialog for choosing camera resolution and FPS."""

    def __init__(self, current_width: int, current_height: int,
                 current_fps: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Camera Settings")
        self.setMinimumWidth(300)
        self.setStyleSheet(
            "QDialog { background: #1a1a2e; color: white; }"
            "QLabel { color: white; font-weight: bold; }"
            "QComboBox {"
            "  background: #252540; color: white;"
            "  border: 1px solid #3a3a5c; border-radius: 4px;"
            "  padding: 4px 8px;"
            "}"
            "QComboBox::drop-down { border: none; }"
            "QComboBox QAbstractItemView {"
            "  background: #252540; color: white;"
            "  selection-background-color: #3a3a5c;"
            "}"
            "QPushButton {"
            "  background: #3a3a5c; color: white; border: none;"
            "  padding: 6px 12px; border-radius: 4px; min-width: 70px;"
            "}"
            "QPushButton:hover { background: #4a4a6c; }"
        )

        layout = QVBoxLayout(self)

        # Resolution
        res_row = QHBoxLayout()
        res_row.addWidget(QLabel("Resolution:"))
        self._res_combo = QComboBox()
        best_idx = 0
        best_dist = float("inf")
        for i, (w, h) in enumerate(_RESOLUTIONS):
            self._res_combo.addItem(f"{w}x{h}", (w, h))
            dist = abs(w - current_width) + abs(h - current_height)
            if dist < best_dist:
                best_dist = dist
                best_idx = i
        self._res_combo.setCurrentIndex(best_idx)
        res_row.addWidget(self._res_combo, stretch=1)
        layout.addLayout(res_row)

        # FPS
        fps_row = QHBoxLayout()
        fps_row.addWidget(QLabel("FPS:"))
        self._fps_combo = QComboBox()
        best_fps_idx = 0
        best_fps_dist = float("inf")
        for i, fps in enumerate(_FPS_OPTIONS):
            self._fps_combo.addItem(str(int(fps)), fps)
            dist = abs(fps - current_fps)
            if dist < best_fps_dist:
                best_fps_dist = dist
                best_fps_idx = i
        self._fps_combo.setCurrentIndex(best_fps_idx)
        fps_row.addWidget(self._fps_combo, stretch=1)
        layout.addLayout(fps_row)

        layout.addSpacing(8)

        # OK / Cancel
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def selected_settings(self) -> tuple[int, int, float]:
        """Return (width, height, fps) chosen by the user."""
        w, h = self._res_combo.currentData()
        fps = self._fps_combo.currentData()
        return (w, h, fps)
