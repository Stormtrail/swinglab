"""Camera selection dialog — shows available cameras before opening."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QDialogButtonBox, QApplication,
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon, QImage

from . import theme


class CameraPickerDialog(QDialog):
    """Dialog that enumerates cameras and lets the user pick one."""

    def __init__(self, parent=None, exclude_indices: set[int] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Select Camera")
        self.setMinimumSize(400, 300)

        self._exclude = exclude_indices or set()
        self._selected_index: int | None = None

        layout = QVBoxLayout(self)

        # Header
        self._header = QLabel("Available Cameras")
        layout.addWidget(self._header)

        # Camera list
        self._list = QListWidget()
        self._list.setIconSize(QSize(160, 120))
        self._list.itemDoubleClicked.connect(self._on_double_click)
        self._list.currentItemChanged.connect(self._on_selection_changed)
        layout.addWidget(self._list)

        # Status
        self._status = QLabel("Scanning for cameras...")
        layout.addWidget(self._status)

        # Buttons
        btn_layout = QHBoxLayout()

        self._refresh_btn = QPushButton("Refresh")
        self._refresh_btn.clicked.connect(self._scan)
        btn_layout.addWidget(self._refresh_btn)

        btn_layout.addStretch()

        self._ok_btn = QPushButton("Open Camera")
        self._ok_btn.setEnabled(False)
        self._ok_btn.clicked.connect(self.accept)
        btn_layout.addWidget(self._ok_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

        # Scan on open
        self._scan()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
            f"QListWidget {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"  font-size: 13px;"
            f"}}"
            f"QListWidget::item {{ padding: 8px; }}"
            f"QListWidget::item:selected {{"
            f"  background: {t['button_bg']}; color: {t['text']};"
            f"}}"
            f"QListWidget::item:hover {{ background: {t['surface']}; }}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 8px 16px; border-radius: 4px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QPushButton:disabled {{ background: {t['surface']}; color: {t['text_muted']}; }}"
        )
        self._header.setStyleSheet(
            f"font-size: 14px; font-weight: bold; padding: 4px; color: {t['text']};"
        )
        self._status.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; padding: 2px;")
        self._ok_btn.setStyleSheet(
            f"background: #2266aa; color: white; font-weight: bold; padding: 8px 20px;"
        )

    def _scan(self) -> None:
        """Enumerate cameras and populate the list."""
        self._list.clear()
        self._ok_btn.setEnabled(False)
        self._status.setText("Scanning for cameras...")
        QApplication.processEvents()

        from ..camera.enumerate import enumerate_cameras
        try:
            cameras = enumerate_cameras(exclude_indices=self._exclude)
        except Exception as exc:
            self._status.setText(f"Camera scan failed: {exc}")
            return

        self._list.clear()
        if not cameras:
            self._status.setText("No cameras found.")
            return

        for cam in cameras:
            res_info = f"  ({cam.width}x{cam.height})" if cam.width else ""
            item = QListWidgetItem(f"{cam.name}{res_info}")
            item.setData(Qt.UserRole, cam.index)
            item.setData(Qt.UserRole + 1, cam.backend)
            if cam.thumbnail is not None:
                pixmap = QPixmap()
                pixmap.loadFromData(cam.thumbnail, "JPEG")
                if not pixmap.isNull():
                    item.setIcon(QIcon(pixmap))
            self._list.addItem(item)

        count = self._list.count()
        self._status.setText(f"Found {count} camera{'s' if count != 1 else ''}.")

        if count > 0:
            self._list.setCurrentRow(0)

    def _on_selection_changed(self, current, _previous) -> None:
        self._ok_btn.setEnabled(current is not None)

    def _on_double_click(self, item: QListWidgetItem) -> None:
        self.accept()

    def selected_camera(self) -> tuple[int, str, int | None] | None:
        """Return (device_index, label, backend) of the selected camera, or None."""
        item = self._list.currentItem()
        if item is None:
            return None
        index = item.data(Qt.UserRole)
        name = item.text()
        backend = item.data(Qt.UserRole + 1)
        return (index, name, backend)
