"""Control panel with Connect, Record, Simulate, and Playback buttons."""

from PyQt5.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel
from PyQt5.QtCore import pyqtSignal


class ControlsWidget(QWidget):
    """Toolbar-style control panel emitting signals on user actions."""

    pair_clicked = pyqtSignal()
    connect_clicked = pyqtSignal()
    simulate_clicked = pyqtSignal()
    record_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    playback_clicked = pyqtSignal()
    calibrate_clicked = pyqtSignal()
    camera_clicked = pyqtSignal(bool)
    nova_clicked = pyqtSignal(bool)
    details_clicked = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Brand label
        brand = QLabel("Shanktuary Swing Lab")
        brand.setStyleSheet(
            "font-size: 13px; font-weight: bold; color: white;"
            " padding-right: 10px;"
        )
        layout.addWidget(brand)

        self._pair_btn = QPushButton("Pair Board")
        self._pair_btn.clicked.connect(self.pair_clicked.emit)
        layout.addWidget(self._pair_btn)

        self._connect_btn = QPushButton("Connect Board")
        self._connect_btn.clicked.connect(self.connect_clicked.emit)
        layout.addWidget(self._connect_btn)

        self._simulate_btn = QPushButton("Simulate")
        self._simulate_btn.clicked.connect(self.simulate_clicked.emit)
        layout.addWidget(self._simulate_btn)

        self._record_btn = QPushButton("Recording")
        self._record_btn.setCheckable(True)
        self._record_btn.clicked.connect(self._on_record_toggle)
        layout.addWidget(self._record_btn)

        self._playback_btn = QPushButton("Playback...")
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

        self._status = QLabel("Disconnected")
        self._status.setStyleSheet("color: gray; padding-left: 10px;")
        layout.addWidget(self._status, stretch=1)

    def _on_record_toggle(self, checked: bool) -> None:
        if checked:
            self._record_btn.setText("Stop Recording")
            self._record_btn.setStyleSheet("background: #cc3333;")
            self.record_clicked.emit()
        else:
            self._record_btn.setText("Recording")
            self._record_btn.setStyleSheet("")
            self.stop_clicked.emit()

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
        self._record_btn.setChecked(active)
        if active:
            self._record_btn.setText("Stop Recording")
            self._record_btn.setStyleSheet("background: #cc3333;")
        else:
            self._record_btn.setText("Recording")
            self._record_btn.setStyleSheet("")

    def set_review_mode(self, active: bool) -> None:
        """Disable record/playback buttons while in review mode."""
        self._record_btn.setEnabled(not active)
        self._playback_btn.setEnabled(not active)
        self._playback_btn.setText("In Review..." if active else "Playback...")
