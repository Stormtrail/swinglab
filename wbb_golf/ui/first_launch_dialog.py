"""First-launch wizard showing OS-specific Bluetooth pairing instructions."""

import sys

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout,
)
from PySide6.QtCore import Qt, Signal

from . import theme


def _detect_os() -> str:
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        return "macos"
    return "linux"


_INSTRUCTIONS = {
    "windows": (
        "Windows Bluetooth Setup",
        "<ol>"
        "<li>Turn the Wii Balance Board upside-down and open the battery compartment.</li>"
        "<li>Open <b>Settings \u2192 Bluetooth &amp; devices \u2192 Add device</b>.</li>"
        "<li>Click <b>Bluetooth</b>.</li>"
        "<li>Press the red <b>SYNC</b> button inside the battery compartment. "
        "The blue LED on the board will start blinking.</li>"
        "<li>Select <b>Nintendo RVL-WBC-01</b> when it appears.</li>"
        "<li>When prompted for a PIN, use the <b>Pair Board</b> button below "
        "to get your PIN \u2014 leaving it blank will <b>not</b> work on Windows.</li>"
        "<li>Wait for Windows to finish pairing.</li>"
        "<li>Click <b>Connect Board</b> below to start using your board \u2014 "
        "the LED will stay solid once connected.</li>"
        "</ol>"
        "<p><i>Repeat for a second board if using a dual-board setup.</i></p>"
    ),
    "macos": (
        "macOS Bluetooth Setup",
        "<ol>"
        "<li>Turn the Wii Balance Board upside-down and open the battery compartment.</li>"
        "<li>Open <b>System Settings \u2192 Bluetooth</b>.</li>"
        "<li>Press the red <b>SYNC</b> button inside the battery compartment. "
        "The blue LED on the board will start blinking.</li>"
        "<li>Click <b>Connect</b> next to <b>Nintendo RVL-WBC-01</b> when it appears.</li>"
        "<li>Wait for macOS to finish pairing.</li>"
        "<li>Click <b>Connect Board</b> below to start using your board \u2014 "
        "the LED will stay solid once connected.</li>"
        "</ol>"
        "<p><i>Repeat for a second board if using a dual-board setup.</i></p>"
    ),
    "linux": (
        "Linux Bluetooth Setup",
        "<ol>"
        "<li>Turn the Wii Balance Board upside-down and open the battery compartment.</li>"
        "<li>Open your Bluetooth manager (e.g. <b>blueman-manager</b> or "
        "<b>GNOME Bluetooth settings</b>).</li>"
        "<li>Press the red <b>SYNC</b> button inside the battery compartment. "
        "The blue LED on the board will start blinking.</li>"
        "<li>Click <b>Pair</b> next to <b>Nintendo RVL-WBC-01</b> when it appears.</li>"
        "<li>Once paired, <b>trust</b> the device so it auto-reconnects.</li>"
        "<li>Wait for pairing to finish.</li>"
        "<li>Click <b>Connect Board</b> below to start using your board \u2014 "
        "the LED will stay solid once connected.</li>"
        "</ol>"
        "<p><b>Terminal alternative (bluetoothctl):</b></p>"
        "<pre>"
        "bluetoothctl\n"
        "  scan on\n"
        "  # press SYNC on the board\n"
        "  pair &lt;MAC_ADDRESS&gt;\n"
        "  trust &lt;MAC_ADDRESS&gt;\n"
        "  connect &lt;MAC_ADDRESS&gt;\n"
        "</pre>"
        "<p><i>Repeat for a second board if using a dual-board setup.</i></p>"
    ),
}


class FirstLaunchDialog(QDialog):
    """Shows OS-specific Bluetooth pairing instructions on first launch."""

    pair_requested = Signal()
    connect_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        os_key = _detect_os()
        title, body_html = _INSTRUCTIONS[os_key]

        self.setWindowTitle("Welcome to Shanktuary Swing Lab")
        self.setMinimumWidth(520)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        welcome = QLabel("Welcome to Shanktuary Swing Lab!")
        welcome.setAlignment(Qt.AlignCenter)
        welcome.setStyleSheet("font-size: 18px; font-weight: bold; padding: 8px;")
        layout.addWidget(welcome)

        subtitle = QLabel(
            "Let's get your Wii Balance Board connected.\n"
            "Follow the steps below for your operating system."
        )
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 13px; padding-bottom: 8px;")
        layout.addWidget(subtitle)

        heading = QLabel(title)
        heading.setStyleSheet("font-size: 15px; font-weight: bold;")
        layout.addWidget(heading)

        instructions = QLabel(body_html)
        instructions.setWordWrap(True)
        instructions.setTextFormat(Qt.RichText)
        instructions.setStyleSheet("font-size: 13px; line-height: 1.4;")
        layout.addWidget(instructions)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        # Show Pair Board button on Windows
        if os_key == "windows":
            pair_btn = QPushButton("Pair Board")
            pair_btn.setMinimumWidth(120)
            pair_btn.setStyleSheet(
                "background: #2266aa; color: white; padding: 8px 16px;"
                " font-weight: bold; border-radius: 4px;"
            )
            pair_btn.clicked.connect(self.pair_requested.emit)
            btn_row.addWidget(pair_btn)

        connect_btn = QPushButton("Connect Board")
        connect_btn.setMinimumWidth(120)
        connect_btn.setStyleSheet(
            "background: #22aa44; color: white; padding: 8px 16px;"
            " font-weight: bold; border-radius: 4px;"
        )
        connect_btn.clicked.connect(self.connect_requested.emit)
        btn_row.addWidget(connect_btn)

        ok_btn = QPushButton("Got it!")
        ok_btn.setMinimumWidth(120)
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self._apply_theme()

    def _apply_theme(self):
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
        )
