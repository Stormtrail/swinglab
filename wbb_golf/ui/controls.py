"""Control panel with Connect, Record, and Playback buttons."""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel
from PySide6.QtCore import Signal, Qt

from . import theme


class ControlsWidget(QWidget):
    """Toolbar-style control panel emitting signals on user actions."""

    pair_clicked = Signal()
    connect_clicked = Signal()
    tare_clicked = Signal()
    record_clicked = Signal()
    playback_clicked = Signal()
    calibrate_clicked = Signal()
    camera_clicked = Signal(bool)
    nova_clicked = Signal(bool)
    details_clicked = Signal(bool)
    obs_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Brand label
        self._brand = QLabel("Shanktuary Swing Lab")
        layout.addWidget(self._brand)

        self._pair_btn = QPushButton("Pair Board")
        self._pair_btn.clicked.connect(self.pair_clicked.emit)
        layout.addWidget(self._pair_btn)

        self._connect_btn = QPushButton("Connect Board")
        self._connect_btn.clicked.connect(self.connect_clicked.emit)
        layout.addWidget(self._connect_btn)

        self._tare_btn = QPushButton("Tare")
        self._tare_btn.setToolTip("Zero the sensors (step off boards first)")
        self._tare_btn.clicked.connect(self.tare_clicked.emit)
        layout.addWidget(self._tare_btn)

        self._record_btn = QPushButton("Recording Studio")
        self._record_btn.clicked.connect(self.record_clicked.emit)
        layout.addWidget(self._record_btn)

        self._playback_btn = QPushButton("Swing Replay...")
        self._playback_btn.clicked.connect(self.playback_clicked.emit)
        layout.addWidget(self._playback_btn)

        self._calibrate_btn = QPushButton("Calibrate Stance")
        self._calibrate_btn.clicked.connect(self.calibrate_clicked.emit)
        layout.addWidget(self._calibrate_btn)

        self._camera_btn = QPushButton("Camera")
        self._camera_btn.setCheckable(True)
        self._camera_btn.clicked.connect(self._on_camera_toggle)
        layout.addWidget(self._camera_btn)

        self._nova_btn = QPushButton("Nova")
        self._nova_btn.setCheckable(True)
        self._nova_btn.clicked.connect(self._on_nova_toggle)
        layout.addWidget(self._nova_btn)

        self._details_btn = QPushButton("Details")
        self._details_btn.setCheckable(True)
        self._details_btn.clicked.connect(self._on_details_toggle)
        layout.addWidget(self._details_btn)

        self._obs_btn = QPushButton("OBS")
        self._obs_btn.setToolTip("Configure OBS stream overlay")
        self._obs_btn.clicked.connect(self.obs_clicked.emit)
        layout.addWidget(self._obs_btn)

        self._theme_btn = QPushButton()
        self._theme_btn.setFixedSize(28, 28)
        self._theme_btn.setCursor(Qt.PointingHandCursor)
        self._theme_btn.setToolTip("Toggle light/dark mode")
        self._theme_btn.clicked.connect(theme.toggle)
        layout.addWidget(self._theme_btn)

        self._status = QLabel("Disconnected")
        self._status.setStyleSheet("color: gray; padding-left: 10px;")
        layout.addWidget(self._status, stretch=1)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def set_status(self, text: str, color: str = "gray") -> None:
        self._status.setText(text)
        self._status.setStyleSheet(f"color: {color}; padding-left: 10px;")

    def _on_camera_toggle(self, checked: bool) -> None:
        if checked:
            self._camera_btn.setText("Stop Camera")
        else:
            self._camera_btn.setText("Camera")
        self.camera_clicked.emit(checked)

    def set_camera_active(self, active: bool) -> None:
        """Programmatically update camera button state."""
        self._camera_btn.setChecked(active)
        self._camera_btn.setText("Stop Camera" if active else "Camera")

    def _on_nova_toggle(self, checked: bool) -> None:
        if checked:
            self._nova_btn.setText("Stop Nova")
        else:
            self._nova_btn.setText("Nova")
        self.nova_clicked.emit(checked)

    def set_nova_active(self, active: bool) -> None:
        """Programmatically update Nova button state."""
        self._nova_btn.setChecked(active)
        self._nova_btn.setText("Stop Nova" if active else "Nova")

    def _on_details_toggle(self, checked: bool) -> None:
        self._details_btn.setText("Hide Details" if checked else "Details")
        self.details_clicked.emit(checked)

    def set_recording(self, active: bool) -> None:
        """Disable the Recording button while in recording mode."""
        self._record_btn.setEnabled(not active)

    def set_review_mode(self, active: bool) -> None:
        """Disable record/playback buttons while in review mode."""
        self._record_btn.setEnabled(not active)
        self._playback_btn.setEnabled(not active)
        self._playback_btn.setText("In Review..." if active else "Swing Replay...")

    def apply_theme(self) -> None:
        t = theme.current_theme()
        is_dark = theme.current_mode() == theme.ThemeMode.DARK
        self._brand.setStyleSheet(
            f"font-size: 13px; font-weight: bold; color: {t['text']};"
            f" padding-right: 10px;"
        )
        icon = "\u263e" if is_dark else "\u2600"  # moon / sun
        self._theme_btn.setText(icon)
        self._theme_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: none; border-radius: 14px; font-size: 16px; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )
