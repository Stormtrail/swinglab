"""Bluetooth pairing dialog for Wii Balance Board on Windows."""

import subprocess
import sys

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QGroupBox, QMessageBox, QApplication,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from . import theme
from .responsive_layout import scrollable_body, fit_dialog


class PairDialog(QDialog):
    """Dialog that computes and displays the Bluetooth PIN for pairing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Pair Wii Balance Board")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        body = scrollable_body(layout)

        self._pin_text = ""  # store raw PIN for clipboard
        self._pin_bytes = b""  # store raw PIN bytes

        # --- PIN display section ---
        pin_group = QGroupBox("Your Pairing PIN")
        pin_layout = QVBoxLayout(pin_group)

        self._pin_label = QLabel("Detecting Bluetooth adapter...")
        self._pin_label.setAlignment(Qt.AlignCenter)
        self._pin_label.setWordWrap(True)
        pin_font = QFont("Consolas", 28, QFont.Bold)
        self._pin_label.setFont(pin_font)
        self._pin_label.setStyleSheet("color: #66ccff; padding: 12px;")
        self._pin_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        pin_layout.addWidget(self._pin_label)

        self._mac_info = QLabel("")
        self._mac_info.setAlignment(Qt.AlignCenter)
        self._mac_info.setStyleSheet("color: #888; font-size: 11px;")
        pin_layout.addWidget(self._mac_info)

        # Copy button
        copy_btn = QPushButton("Copy PIN to Clipboard")
        copy_btn.clicked.connect(self._copy_pin)
        pin_layout.addWidget(copy_btn, alignment=Qt.AlignCenter)

        body.addWidget(pin_group)

        # --- Manual MAC entry fallback ---
        manual_group = QGroupBox("Manual Entry (if auto-detect fails)")
        manual_layout = QHBoxLayout(manual_group)

        manual_layout.addWidget(QLabel("BT MAC:"))
        self._mac_input = QLineEdit()
        self._mac_input.setPlaceholderText("e.g. A1B2C3D4E5F6 or A1:B2:C3:D4:E5:F6")
        self._mac_input.setMaxLength(17)
        manual_layout.addWidget(self._mac_input, stretch=1)

        calc_btn = QPushButton("Calculate PIN")
        calc_btn.clicked.connect(self._on_manual_calc)
        manual_layout.addWidget(calc_btn)

        body.addWidget(manual_group)

        # --- Instructions ---
        steps_group = QGroupBox("Pairing Steps")
        steps_layout = QVBoxLayout(steps_group)

        steps = [
            "1. Press the red SYNC button inside the board's battery compartment",
            "2. Open Windows Bluetooth settings (button below)",
            "3. Click 'Add device' then 'Bluetooth'",
            "4. Select 'Nintendo RVL-WBC-01' when it appears",
            "5. When prompted for a PIN, click 'Copy PIN' above and paste it (Ctrl+V)",
            "6. Once paired, close this dialog and click 'Connect Board'",
        ]
        for step in steps:
            lbl = QLabel(step)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("padding: 2px 0;")
            steps_layout.addWidget(lbl)

        body.addWidget(steps_group)

        # --- Action buttons ---
        btn_layout = QHBoxLayout()

        self._bt_settings_btn = QPushButton("Open Bluetooth Settings")
        self._bt_settings_btn.clicked.connect(self._open_bt_settings)
        btn_layout.addWidget(self._bt_settings_btn)

        btn_layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

        # --- Auto-detect MAC on open ---
        self._detect_mac()
        fit_dialog(self, 600, 640)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
            f"QGroupBox {{ color: {t['text']}; border: 1px solid {t['border']};"
            f"  border-radius: 6px; margin-top: 8px; padding-top: 12px; }}"
            f"QGroupBox::title {{ subcontrol-origin: margin;"
            f"  subcontrol-position: top left; padding: 0 6px; }}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 8px 16px; border-radius: 4px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QLineEdit {{"
            f"  background: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['border']};"
            f"  border-radius: 4px; padding: 4px 8px;"
            f"}}"
        )
        self._bt_settings_btn.setStyleSheet(
            f"background: #2266aa; color: white; padding: 10px 20px; font-weight: bold;"
        )
        self._mac_info.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px;")

    def _set_pin(self, mac_hex: str) -> None:
        """Compute and display the PIN for the given MAC."""
        from ..board.bluetooth_windows import (
            mac_to_wii_pin_bytes, mac_to_wii_pin_display,
            mac_has_zero_byte, format_mac_display,
        )

        self._pin_bytes = mac_to_wii_pin_bytes(mac_hex)
        self._pin_text = self._pin_bytes.decode("latin-1")
        display = mac_to_wii_pin_display(mac_hex)

        self._pin_label.setText(display)
        pin_font = QFont("Consolas", 28, QFont.Bold)
        self._pin_label.setFont(pin_font)

        if mac_has_zero_byte(mac_hex):
            self._pin_label.setStyleSheet("color: #ffcc00; padding: 12px;")
            self._mac_info.setText(
                f"Adapter: {format_mac_display(mac_hex)}  —  "
                "PIN contains a null byte (shown as \u2400). "
                "Use 'Copy PIN' to paste it."
            )
        else:
            self._pin_label.setStyleSheet("color: #66ccff; padding: 12px;")
            self._mac_info.setText(f"Adapter: {format_mac_display(mac_hex)}")

    def _detect_mac(self) -> None:
        """Try to auto-detect the host Bluetooth MAC and compute PIN."""
        try:
            from ..board.bluetooth_windows import get_host_bluetooth_mac
            mac = get_host_bluetooth_mac()
            if mac:
                self._mac_input.setText(mac)
                self._set_pin(mac)
            else:
                self._pin_label.setText("Not detected")
                self._pin_label.setStyleSheet(
                    "color: #ff6666; padding: 12px; font-size: 16px;"
                )
                self._mac_info.setText(
                    "Could not find Bluetooth adapter. "
                    "Enter your MAC address manually below."
                )
        except Exception as e:
            self._pin_label.setText("Error")
            self._mac_info.setText(str(e))

    def _on_manual_calc(self) -> None:
        """Calculate PIN from manually entered MAC address."""
        raw = self._mac_input.text().strip().replace(":", "").replace("-", "")
        if len(raw) != 12 or not all(c in "0123456789ABCDEFabcdef" for c in raw):
            QMessageBox.warning(
                self, "Invalid MAC",
                "Enter a 12-hex-digit Bluetooth MAC address.\n"
                "Example: A1B2C3D4E5F6 or A1:B2:C3:D4:E5:F6",
            )
            return
        self._set_pin(raw.upper())

    def _copy_pin(self) -> None:
        """Copy the PIN to the system clipboard."""
        if self._pin_text:
            clipboard = QApplication.clipboard()
            clipboard.setText(self._pin_text)
            self._mac_info.setText(
                self._mac_info.text() + "  —  PIN copied!"
            )

    @staticmethod
    def _open_bt_settings() -> None:
        """Open the Windows Bluetooth settings page."""
        if sys.platform == "win32":
            subprocess.Popen(
                ["explorer", "ms-settings:bluetooth"],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
