"""Control panel with Record, Playback, and Settings buttons."""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel
from PySide6.QtCore import Signal, Qt

from . import theme


class ControlsWidget(QWidget):
    """Toolbar-style control panel emitting signals on user actions."""

    record_clicked = Signal()
    playback_clicked = Signal()
    calibrate_clicked = Signal()
    details_clicked = Signal(bool)
    settings_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Brand label
        self._brand = QLabel("Shanktuary Swing Lab")
        layout.addWidget(self._brand)

        self._record_btn = QPushButton("Recording Studio")
        self._record_btn.clicked.connect(self.record_clicked.emit)
        layout.addWidget(self._record_btn)

        self._playback_btn = QPushButton("Swing Replay...")
        self._playback_btn.clicked.connect(self.playback_clicked.emit)
        layout.addWidget(self._playback_btn)

        self._calibrate_btn = QPushButton("Calibrate Stance")
        self._calibrate_btn.clicked.connect(self.calibrate_clicked.emit)
        layout.addWidget(self._calibrate_btn)

        self._details_btn = QPushButton("Show Details")
        self._details_btn.setCheckable(True)
        self._details_btn.clicked.connect(self._on_details_toggle)
        layout.addWidget(self._details_btn)

        self._settings_btn = QPushButton("\u2699")
        self._settings_btn.setFixedSize(32, 32)
        self._settings_btn.setCursor(Qt.PointingHandCursor)
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.clicked.connect(self.settings_clicked.emit)
        layout.addWidget(self._settings_btn)

        self._theme_btn = QPushButton()
        self._theme_btn.setFixedSize(32, 32)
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

    def _on_details_toggle(self, checked: bool) -> None:
        self._details_btn.setText("Hide Details" if checked else "Show Details")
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
        for btn in (self._theme_btn, self._settings_btn):
            btn.setStyleSheet(
                f"QPushButton {{ background: {t['button_bg']}; color: {t['text']};"
                f" border: none; border-radius: 16px; font-size: 18px; }}"
                f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            )
