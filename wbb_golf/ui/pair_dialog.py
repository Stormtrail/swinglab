"""Bluetooth pairing dialog for Wii Balance Board on Windows."""

import subprocess
import sys

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QGroupBox, QMessageBox,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


class PairDialog(QDialog):
    """Dialog that computes and displays the Bluetooth PIN for pairing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Pair Wii Balance Board")
        self.setMinimumWidth(500)
        self.setStyleSheet(
            "QDialog { background: #1a1a2e; color: white; }"
            "QLabel { color: white; }"
            "QGroupBox { color: white; border: 1px solid #3a3a5c;"
            "  border-radius: 6px; margin-top: 8px; padding-top: 12px; }"
            "QGroupBox::title { subcontrol-origin: margin;"
            "  subcontrol-position: top left; padding: 0 6px; }"
            "QPushButton {"
            "  background: #3a3a5c; color: white; border: none;"
            "  padding: 8px 16px; border-radius: 4px;"
            "}"
            "QPushButton:hover { background: #4a4a6c; }"
            "QLineEdit {"
            "  background: #2a2a4e; color: white; border: 1px solid #3a3a5c;"
            "  border-radius: 4px; padding: 4px 8px;"
            "}"
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # --- PIN display section ---
        pin_group = QGroupBox("Your Pairing PIN")
        pin_layout = QVBoxLayout(pin_group)

        self._pin_label = QLabel("Detecting Bluetooth adapter...")
        self._pin_label.setAlignment(Qt.AlignCenter)
        pin_font = QFont("Consolas", 28, QFont.Bold)
        self._pin_label.setFont(pin_font)
        self._pin_label.setStyleSheet("color: #66ccff; padding: 12px;")
        self._pin_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        pin_layout.addWidget(self._pin_label)

        self._mac_info = QLabel("")
        self._mac_info.setAlignment(Qt.AlignCenter)
        self._mac_info.setStyleSheet("color: #888; font-size: 11px;")
        pin_layout.addWidget(self._mac_info)

        layout.addWidget(pin_group)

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

        layout.addWidget(manual_group)

        # --- Instructions ---
        steps_group = QGroupBox("Pairing Steps")
        steps_layout = QVBoxLayout(steps_group)

        steps = [
            "1. Press the red SYNC button inside the board's battery compartment",
            "2. Open Windows Bluetooth settings (button below)",
            "3. Click 'Add device' then 'Bluetooth'",
            "4. Select 'Nintendo RVL-WBC-01' when it appears",
            "5. When prompted for a PIN, type the code shown above",
            "6. Once paired, close this dialog and click 'Connect Board'",
        ]
        for step in steps:
            lbl = QLabel(step)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("padding: 2px 0;")
            steps_layout.addWidget(lbl)

        layout.addWidget(steps_group)

        # --- Action buttons ---
        btn_layout = QHBoxLayout()

        bt_settings_btn = QPushButton("Open Bluetooth Settings")
        bt_settings_btn.setStyleSheet(
            "background: #2266aa; padding: 10px 20px; font-weight: bold;"
        )
        bt_settings_btn.clicked.connect(self._open_bt_settings)
        btn_layout.addWidget(bt_settings_btn)

        btn_layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

        # --- Auto-detect MAC on open ---
        self._detect_mac()

    def _detect_mac(self) -> None:
        """Try to auto-detect the host Bluetooth MAC and compute PIN."""
        try:
            from ..board.bluetooth_windows import (
                get_host_bluetooth_mac,
                mac_to_wii_pin_display,
                format_mac_display,
            )
            mac = get_host_bluetooth_mac()
            if mac:
                pin = mac_to_wii_pin_display(mac)
                self._pin_label.setText(pin)
                self._mac_info.setText(
                    f"Detected adapter: {format_mac_display(mac)}"
                )
                self._mac_input.setText(mac)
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

        from ..board.bluetooth_windows import mac_to_wii_pin_display, format_mac_display
        pin = mac_to_wii_pin_display(raw.upper())
        self._pin_label.setText(pin)
        self._pin_label.setStyleSheet("color: #66ccff; padding: 12px;")
        pin_font = QFont("Consolas", 28, QFont.Bold)
        self._pin_label.setFont(pin_font)
        self._mac_info.setText(f"MAC: {format_mac_display(raw.upper())}")

    @staticmethod
    def _open_bt_settings() -> None:
        """Open the Windows Bluetooth settings page."""
        if sys.platform == "win32":
            subprocess.Popen(
                ["explorer", "ms-settings:bluetooth"],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
