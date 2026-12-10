"""Per-camera resolution and FPS settings dialog with manual entry."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QDialogButtonBox, QSpinBox,
)

from . import theme
from .responsive_layout import fit_dialog

_RESOLUTIONS = [
    (640, 480),
    (1024, 768),
    (1280, 720),
    (1920, 1080),
]

_FPS_OPTIONS = [15, 24, 30, 60, 120, 210, 240]


_ROTATION_OPTIONS = [
    (0, "0\u00b0 (No rotation)"),
    (90, "90\u00b0 CW"),
    (180, "180\u00b0"),
    (270, "90\u00b0 CCW"),
]


class CameraSettingsDialog(QDialog):
    """Dialog for choosing camera resolution, FPS, and rotation.

    Provides preset dropdowns for common values and manual spin-box
    entry for custom width, height, and FPS.
    """

    def __init__(self, current_width: int, current_height: int,
                 current_fps: float, current_rotation: int = 0,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Camera Settings")
        self.setMinimumWidth(340)
        self.setMinimumHeight(300)
        self.resize(420, 520)
        self.setSizeGripEnabled(True)

        layout = QVBoxLayout(self)

        # -- Resolution preset --
        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Preset:"))
        self._res_combo = QComboBox()
        self._res_combo.addItem("Custom", None)
        for w, h in _RESOLUTIONS:
            self._res_combo.addItem(f"{w}\u00d7{h}", (w, h))
        self._res_combo.currentIndexChanged.connect(self._on_res_preset)
        preset_row.addWidget(self._res_combo, stretch=1)
        layout.addLayout(preset_row)

        # -- Width / Height spin boxes --
        wh_row = QHBoxLayout()
        wh_row.addWidget(QLabel("Width:"))
        self._width_spin = QSpinBox()
        self._width_spin.setRange(160, 7680)
        self._width_spin.setValue(current_width if current_width > 0 else 1280)
        wh_row.addWidget(self._width_spin)
        wh_row.addWidget(QLabel("\u00d7"))
        self._height_spin = QSpinBox()
        self._height_spin.setRange(120, 4320)
        self._height_spin.setValue(current_height if current_height > 0 else 720)
        wh_row.addWidget(self._height_spin)
        layout.addLayout(wh_row)

        # -- FPS (editable combo for presets + manual entry) --
        fps_row = QHBoxLayout()
        fps_row.addWidget(QLabel("FPS:"))
        self._fps_combo = QComboBox()
        self._fps_combo.setEditable(True)
        for fps_val in _FPS_OPTIONS:
            self._fps_combo.addItem(str(fps_val))
        fps_row.addWidget(self._fps_combo, stretch=1)
        layout.addLayout(fps_row)

        # -- Rotation --
        rot_row = QHBoxLayout()
        rot_row.addWidget(QLabel("Rotation:"))
        self._rot_combo = QComboBox()
        for deg, label in _ROTATION_OPTIONS:
            self._rot_combo.addItem(label, deg)
        rot_row.addWidget(self._rot_combo, stretch=1)
        layout.addLayout(rot_row)

        # Select matching presets for current values
        self._select_matching_preset(current_width, current_height,
                                     current_fps, current_rotation)

        layout.addSpacing(8)

        # OK / Cancel
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()
        fit_dialog(self, 420, 520)

    def _select_matching_preset(self, w: int, h: int, fps: float,
                               rotation: int = 0) -> None:
        """Select the preset matching current values, or 'Custom'."""
        matched = False
        for i in range(1, self._res_combo.count()):
            data = self._res_combo.itemData(i)
            if data == (w, h):
                self._res_combo.setCurrentIndex(i)
                matched = True
                break
        if not matched:
            self._res_combo.setCurrentIndex(0)

        # FPS — find closest match or set text directly
        fps_int = int(round(fps))
        idx = self._fps_combo.findText(str(fps_int))
        if idx >= 0:
            self._fps_combo.setCurrentIndex(idx)
        else:
            self._fps_combo.setEditText(str(fps_int))

        # Rotation — find matching entry
        for i in range(self._rot_combo.count()):
            if self._rot_combo.itemData(i) == rotation:
                self._rot_combo.setCurrentIndex(i)
                break

    def _on_res_preset(self, index: int) -> None:
        data = self._res_combo.itemData(index)
        if data is not None:
            w, h = data
            self._width_spin.setValue(w)
            self._height_spin.setValue(h)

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
            f"QSpinBox {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"  padding: 4px 8px;"
            f"}}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 6px 12px; border-radius: 4px; min-width: 70px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )

    def selected_settings(self) -> tuple[int, int, float, int]:
        """Return (width, height, fps, rotation) chosen by the user."""
        w = self._width_spin.value()
        h = self._height_spin.value()
        try:
            fps = float(self._fps_combo.currentText())
        except ValueError:
            fps = 30.0
        fps = max(1.0, min(fps, 500.0))
        rotation = self._rot_combo.currentData() or 0
        return (w, h, fps, rotation)
