"""Per-camera resolution and FPS settings dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QDialogButtonBox,
)

from . import theme

_RESOLUTIONS = [
    (640, 480),
    (1024, 768),
    (1280, 720),
    (1920, 1080),
]

_FPS_OPTIONS = [15.0, 24.0, 30.0, 60.0, 120.0, 210.0, 240.0]


class CameraSettingsDialog(QDialog):
    """Dialog for choosing camera resolution and FPS."""

    def __init__(self, current_width: int, current_height: int,
                 current_fps: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Camera Settings")
        self.setMinimumWidth(300)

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

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; font-weight: bold; }}"
            f"QComboBox {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"  padding: 4px 8px;"
            f"}}"
            f"QComboBox::drop-down {{ border: none; }}"
            f"QComboBox QAbstractItemView {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  selection-background-color: {t['button_bg']};"
            f"}}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 6px 12px; border-radius: 4px; min-width: 70px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )

    def selected_settings(self) -> tuple[int, int, float]:
        """Return (width, height, fps) chosen by the user."""
        w, h = self._res_combo.currentData()
        fps = self._fps_combo.currentData()
        return (w, h, fps)
