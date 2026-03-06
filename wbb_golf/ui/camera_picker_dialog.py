"""Camera selection dialog — shows available cameras before opening."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QDialogButtonBox, QApplication,
)
from PyQt5.QtCore import Qt


class CameraPickerDialog(QDialog):
    """Dialog that enumerates cameras and lets the user pick one."""

    def __init__(self, parent=None, exclude_indices: set[int] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Select Camera")
        self.setMinimumSize(400, 300)
        self.setStyleSheet(
            "QDialog { background: #1a1a2e; color: white; }"
            "QLabel { color: white; }"
            "QListWidget {"
            "  background: #252540; color: white;"
            "  border: 1px solid #3a3a5c; border-radius: 4px;"
            "  font-size: 13px;"
            "}"
            "QListWidget::item { padding: 8px; }"
            "QListWidget::item:selected {"
            "  background: #3a3a5c; color: white;"
            "}"
            "QListWidget::item:hover { background: #2a2a4e; }"
            "QPushButton {"
            "  background: #3a3a5c; color: white; border: none;"
            "  padding: 8px 16px; border-radius: 4px;"
            "}"
            "QPushButton:hover { background: #4a4a6c; }"
            "QPushButton:disabled { background: #2a2a3c; color: #666; }"
        )

        self._exclude = exclude_indices or set()
        self._selected_index: int | None = None

        layout = QVBoxLayout(self)

        # Header
        header = QLabel("Available Cameras")
        header.setStyleSheet("font-size: 14px; font-weight: bold; padding: 4px;")
        layout.addWidget(header)

        # Camera list
        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(self._on_double_click)
        self._list.currentItemChanged.connect(self._on_selection_changed)
        layout.addWidget(self._list)

        # Status
        self._status = QLabel("Scanning for cameras...")
        self._status.setStyleSheet("color: #888; font-size: 11px; padding: 2px;")
        layout.addWidget(self._status)

        # Buttons
        btn_layout = QHBoxLayout()

        self._refresh_btn = QPushButton("Refresh")
        self._refresh_btn.clicked.connect(self._scan)
        btn_layout.addWidget(self._refresh_btn)

        btn_layout.addStretch()

        self._ok_btn = QPushButton("Open Camera")
        self._ok_btn.setEnabled(False)
        self._ok_btn.setStyleSheet(
            "background: #2266aa; font-weight: bold; padding: 8px 20px;"
        )
        self._ok_btn.clicked.connect(self.accept)
        btn_layout.addWidget(self._ok_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)

        # Scan on open
        self._scan()

    def _scan(self) -> None:
        """Enumerate cameras and populate the list."""
        self._list.clear()
        self._ok_btn.setEnabled(False)
        self._status.setText("Scanning for cameras...")
        QApplication.processEvents()

        from ..camera.enumerate import enumerate_cameras
        cameras = enumerate_cameras()

        self._list.clear()
        if not cameras:
            self._status.setText("No cameras found.")
            return

        for cam in cameras:
            if cam.index in self._exclude:
                continue
            res_info = f"  ({cam.width}x{cam.height})" if cam.width else ""
            item = QListWidgetItem(f"{cam.name}{res_info}")
            item.setData(Qt.UserRole, cam.index)
            self._list.addItem(item)

        count = self._list.count()
        self._status.setText(f"Found {count} camera{'s' if count != 1 else ''}.")

        if count > 0:
            self._list.setCurrentRow(0)

    def _on_selection_changed(self, current, _previous) -> None:
        self._ok_btn.setEnabled(current is not None)

    def _on_double_click(self, item: QListWidgetItem) -> None:
        self.accept()

    def selected_camera(self) -> tuple[int, str] | None:
        """Return (device_index, label) of the selected camera, or None."""
        item = self._list.currentItem()
        if item is None:
            return None
        index = item.data(Qt.UserRole)
        name = item.text()
        return (index, name)
