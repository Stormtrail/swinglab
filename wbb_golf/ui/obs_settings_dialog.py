"""Dialog for configuring which metrics appear on the OBS overlay."""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QPushButton, QGroupBox, QScrollArea, QWidget,
)
from PySide6.QtCore import Qt, Signal

from ..obs.server import METRIC_CATALOG, DEFAULT_VISIBLE, OBSOverlayServer
from .responsive_layout import fit_dialog


class OBSSettingsDialog(QDialog):
    """In-app dialog to toggle OBS overlay metrics and start/stop the server."""

    server_toggled = Signal(bool)  # True = started, False = stopped

    def __init__(self, obs_server: OBSOverlayServer, parent=None) -> None:
        super().__init__(parent)
        self._obs = obs_server
        self._checkboxes: dict[str, QCheckBox] = {}

        self.setWindowTitle("OBS Overlay Settings")
        self.setMinimumWidth(350)
        self.setMinimumHeight(300)
        self.resize(440, 500)
        self.setSizeGripEnabled(True)

        layout = QVBoxLayout(self)

        # Server start/stop row
        server_row = QHBoxLayout()
        self._status_label = QLabel()
        self._status_label.setTextFormat(Qt.TextFormat.RichText)
        self._status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        server_row.addWidget(self._status_label, stretch=1)

        self._toggle_btn = QPushButton()
        self._toggle_btn.setFixedWidth(100)
        self._toggle_btn.clicked.connect(self._on_toggle_server)
        server_row.addWidget(self._toggle_btn)

        layout.addLayout(server_row)

        # Scrollable metric toggles grouped by category
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll_widget = QWidget()
        self._scroll_layout = QVBoxLayout(scroll_widget)
        self._scroll_layout.setSpacing(8)

        current_category = None
        group_layout = None

        for key, label, category in METRIC_CATALOG:
            if category != current_category:
                current_category = category
                group = QGroupBox(category)
                group_layout = QVBoxLayout(group)
                group_layout.setSpacing(2)
                self._scroll_layout.addWidget(group)

            cb = QCheckBox(label)
            cb.setChecked(key in obs_server.visible_metrics)
            cb.toggled.connect(lambda checked, k=key: self._on_toggle(k, checked))
            self._checkboxes[key] = cb
            group_layout.addWidget(cb)

        self._scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        self._scroll_area = scroll
        layout.addWidget(scroll, stretch=1)

        # Buttons
        btn_row = QHBoxLayout()
        all_btn = QPushButton("Select All")
        all_btn.clicked.connect(self._select_all)
        none_btn = QPushButton("Select None")
        none_btn.clicked.connect(self._select_none)
        reset_btn = QPushButton("Reset Defaults")
        reset_btn.clicked.connect(self._reset_defaults)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)

        btn_row.addWidget(all_btn)
        btn_row.addWidget(none_btn)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self._update_server_ui()
        fit_dialog(self, 520, 500)

    def _update_server_ui(self) -> None:
        running = self._obs.is_running
        if running:
            self._status_label.setText(
                f"Server <b style='color:#00cc66'>running</b> at "
                f"<b>{self._obs.url}</b>"
            )
            self._toggle_btn.setText("Stop")
            self._toggle_btn.setStyleSheet(
                "QPushButton { background: #5c1a1a; color: #ff6666; }"
            )
        else:
            self._status_label.setText("Server <b style='color:#999'>stopped</b>")
            self._toggle_btn.setText("Start")
            self._toggle_btn.setStyleSheet(
                "QPushButton { background: #1a5c2a; color: #4ade80; }"
            )
        # Disable metric checkboxes when server is off
        self._scroll_area.setEnabled(running)

    def _on_toggle_server(self) -> None:
        if self._obs.is_running:
            self._obs.stop()
        else:
            self._obs.start()
        self._update_server_ui()
        self.server_toggled.emit(self._obs.is_running)

    def _on_toggle(self, key: str, checked: bool) -> None:
        if checked:
            self._obs.visible_metrics.add(key)
        else:
            self._obs.visible_metrics.discard(key)

    def _select_all(self) -> None:
        for key, cb in self._checkboxes.items():
            cb.setChecked(True)

    def _select_none(self) -> None:
        for key, cb in self._checkboxes.items():
            cb.setChecked(False)

    def _reset_defaults(self) -> None:
        for key, cb in self._checkboxes.items():
            cb.setChecked(key in DEFAULT_VISIBLE)
