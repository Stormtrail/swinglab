"""First-launch wizard — multi-step setup for board, camera, and launch monitor."""

import sys

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QStackedWidget, QWidget, QScrollArea, QFrame, QLayout,
)
from PySide6.QtCore import Qt, Signal

from . import theme
from .responsive_layout import fit_dialog


def _detect_os() -> str:
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        return "macos"
    return "linux"


_BT_INSTRUCTIONS = {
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

# Shared button styles
_BTN_PRIMARY = (
    "background: #22aa44; color: white; padding: 8px 16px;"
    " font-weight: bold; border-radius: 4px;"
)
_BTN_SECONDARY = (
    "background: #2266aa; color: white; padding: 8px 16px;"
    " font-weight: bold; border-radius: 4px;"
)
_BTN_SKIP = (
    "padding: 8px 16px; border-radius: 4px;"
)


class FirstLaunchDialog(QDialog):
    """Multi-step first-launch wizard for board, camera, and launch monitor."""

    pair_requested = Signal()
    connect_requested = Signal()
    camera_requested = Signal()   # enable camera
    nova_requested = Signal()     # enable Nova

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to Shanktuary Swing Lab")
        self.setMinimumWidth(540)
        self.setMinimumHeight(300)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(0)

        self._stack = QStackedWidget()
        layout.addWidget(self._stack, stretch=1)

        # Build pages
        self._build_welcome_page()
        self._build_board_page()
        self._build_camera_page()
        self._build_nova_page()
        self._build_done_page()

        self._stack.setCurrentIndex(0)
        self._apply_theme()
        fit_dialog(self, 640, 600)

    def _add_page(self, page: QWidget) -> None:
        # Scroll whole wizard pages at compact effective display sizes.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        scroll.setWidget(page)
        self._stack.addWidget(scroll)

    # -- Page builders --------------------------------------------------------

    def _build_welcome_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)
        lay.addStretch()

        title = QLabel("Welcome to Shanktuary Swing Lab!")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold; padding: 8px;")
        lay.addWidget(title)

        subtitle = QLabel(
            "Let's get you set up. We'll walk through each piece of\n"
            "equipment you have so the app is ready to go."
        )
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 14px; padding: 8px;")
        lay.addWidget(subtitle)

        features = QLabel(
            "<p style='font-size: 13px; line-height: 1.6;'>"
            "<b>Swing Lab supports:</b></p>"
            "<ul style='font-size: 13px; line-height: 1.6;'>"
            "<li><b>Wii Balance Board</b> \u2014 pressure and weight shift analysis</li>"
            "<li><b>Camera</b> \u2014 video capture with skeleton tracking</li>"
            "<li><b>Launch Monitor (Nova)</b> \u2014 ball and club data with auto-capture</li>"
            "</ul>"
            "<p style='font-size: 13px;'>You can skip anything you don't have \u2014 "
            "come back to Settings any time.</p>"
        )
        features.setWordWrap(True)
        features.setTextFormat(Qt.RichText)
        lay.addWidget(features)

        lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        start_btn = QPushButton("Let's Go")
        start_btn.setMinimumWidth(140)
        start_btn.setStyleSheet(_BTN_PRIMARY)
        start_btn.clicked.connect(lambda: self._stack.setCurrentIndex(1))
        btn_row.addWidget(start_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._add_page(page)

    def _build_board_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)

        header = QLabel("Step 1: Balance Board")
        header.setStyleSheet("font-size: 16px; font-weight: bold; padding: 4px;")
        lay.addWidget(header)

        question = QLabel("Do you have a Wii Balance Board to connect?")
        question.setStyleSheet("font-size: 14px; padding: 4px;")
        lay.addWidget(question)

        os_key = _detect_os()
        title, body_html = _BT_INSTRUCTIONS[os_key]

        heading = QLabel(title)
        heading.setStyleSheet("font-size: 14px; font-weight: bold; padding-top: 4px;")
        lay.addWidget(heading)

        instructions = QLabel(body_html)
        instructions.setWordWrap(True)
        instructions.setTextFormat(Qt.RichText)
        instructions.setStyleSheet("font-size: 12px; line-height: 1.3;")
        lay.addWidget(instructions)

        lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        if os_key == "windows":
            pair_btn = QPushButton("Pair Board")
            pair_btn.setMinimumWidth(120)
            pair_btn.setStyleSheet(_BTN_SECONDARY)
            pair_btn.clicked.connect(self.pair_requested.emit)
            btn_row.addWidget(pair_btn)

        connect_btn = QPushButton("Connect Board")
        connect_btn.setMinimumWidth(120)
        connect_btn.setStyleSheet(_BTN_PRIMARY)
        connect_btn.clicked.connect(self.connect_requested.emit)
        btn_row.addWidget(connect_btn)

        skip_btn = QPushButton("Skip")
        skip_btn.setMinimumWidth(80)
        skip_btn.setStyleSheet(_BTN_SKIP)
        skip_btn.clicked.connect(lambda: self._stack.setCurrentIndex(2))
        btn_row.addWidget(skip_btn)

        next_btn = QPushButton("Next \u2192")
        next_btn.setMinimumWidth(80)
        next_btn.setStyleSheet(_BTN_SKIP)
        next_btn.clicked.connect(lambda: self._stack.setCurrentIndex(2))
        btn_row.addWidget(next_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._add_page(page)

    def _build_camera_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)

        header = QLabel("Step 2: Camera")
        header.setStyleSheet("font-size: 16px; font-weight: bold; padding: 4px;")
        lay.addWidget(header)

        question = QLabel("Do you want to set up a camera for video capture?")
        question.setStyleSheet("font-size: 14px; padding: 4px;")
        lay.addWidget(question)

        info = QLabel(
            "<p style='font-size: 13px; line-height: 1.5;'>"
            "Swing Lab can capture video from any webcam and overlay a "
            "<b>skeleton tracker</b> (MediaPipe) for pose analysis.</p>"
            "<p style='font-size: 13px; line-height: 1.5;'>"
            "When paired with a launch monitor, video is <b>automatically clipped</b> "
            "with each shot so you can review your swing instantly.</p>"
            "<p style='font-size: 13px; line-height: 1.5; color: #999;'>"
            "You can add or remove cameras later from Settings \u2192 Integrations.</p>"
        )
        info.setWordWrap(True)
        info.setTextFormat(Qt.RichText)
        lay.addWidget(info)

        lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        yes_btn = QPushButton("Enable Camera")
        yes_btn.setMinimumWidth(140)
        yes_btn.setStyleSheet(_BTN_PRIMARY)
        yes_btn.clicked.connect(self._on_camera_yes)
        btn_row.addWidget(yes_btn)

        skip_btn = QPushButton("Skip")
        skip_btn.setMinimumWidth(80)
        skip_btn.setStyleSheet(_BTN_SKIP)
        skip_btn.clicked.connect(lambda: self._stack.setCurrentIndex(3))
        btn_row.addWidget(skip_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._add_page(page)

    def _build_nova_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)

        header = QLabel("Step 3: Launch Monitor")
        header.setStyleSheet("font-size: 16px; font-weight: bold; padding: 4px;")
        lay.addWidget(header)

        question = QLabel("Do you have a launch monitor (e.g. Full Swing KIT / Nova)?")
        question.setStyleSheet("font-size: 14px; padding: 4px;")
        lay.addWidget(question)

        info = QLabel(
            "<p style='font-size: 13px; line-height: 1.5;'>"
            "Swing Lab connects to the <b>Nova launch monitor</b> via your local network "
            "to receive ball speed, spin, launch angle, and club data in real time.</p>"
            "<p style='font-size: 13px; line-height: 1.5;'>"
            "Shots are recorded automatically and linked with video and force plate data "
            "for complete swing analysis.</p>"
            "<p style='font-size: 13px; line-height: 1.5; color: #999;'>"
            "You can enable or disable this later from Settings \u2192 Integrations.</p>"
        )
        info.setWordWrap(True)
        info.setTextFormat(Qt.RichText)
        lay.addWidget(info)

        lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        yes_btn = QPushButton("Connect Nova")
        yes_btn.setMinimumWidth(140)
        yes_btn.setStyleSheet(_BTN_PRIMARY)
        yes_btn.clicked.connect(self._on_nova_yes)
        btn_row.addWidget(yes_btn)

        skip_btn = QPushButton("Skip")
        skip_btn.setMinimumWidth(80)
        skip_btn.setStyleSheet(_BTN_SKIP)
        skip_btn.clicked.connect(lambda: self._stack.setCurrentIndex(4))
        btn_row.addWidget(skip_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._add_page(page)

    def _build_done_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)
        lay.addStretch()

        title = QLabel("You're all set!")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold; padding: 8px;")
        lay.addWidget(title)

        tips = QLabel(
            "<p style='font-size: 13px; line-height: 1.6; text-align: center;'>"
            "You can change any of these settings at any time from the "
            "<b>Settings</b> button in the toolbar.</p>"
            "<p style='font-size: 13px; line-height: 1.6; text-align: center;'>"
            "<b>Tip:</b> Swing Lab also has an <b>OBS overlay</b> that streams "
            "live data to a browser source \u2014 look for it in Settings \u2192 "
            "Integrations \u2192 Configure OBS.</p>"
        )
        tips.setWordWrap(True)
        tips.setTextFormat(Qt.RichText)
        tips.setAlignment(Qt.AlignCenter)
        lay.addWidget(tips)

        lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        done_btn = QPushButton("Start Using Swing Lab")
        done_btn.setMinimumWidth(200)
        done_btn.setStyleSheet(_BTN_PRIMARY)
        done_btn.clicked.connect(self.accept)
        btn_row.addWidget(done_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._add_page(page)

    # -- Handlers -------------------------------------------------------------

    def _on_camera_yes(self) -> None:
        self.camera_requested.emit()
        self._stack.setCurrentIndex(3)

    def _on_nova_yes(self) -> None:
        self.nova_requested.emit()
        self._stack.setCurrentIndex(4)

    def _apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
        )
