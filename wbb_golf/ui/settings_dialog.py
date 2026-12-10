"""Application settings dialog."""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QPushButton, QComboBox, QCheckBox, QSpinBox,
    QWidget, QScrollArea, QFrame, QLayout,
)
from PySide6.QtCore import Signal

from . import theme
from .responsive_layout import fit_dialog


class SettingsDialog(QDialog):
    """Settings for board configuration and integrations."""

    connect_requested = Signal()
    tare_requested = Signal()
    pair_requested = Signal()
    poweroff_requested = Signal()
    camera_toggled = Signal(bool)
    nova_toggled = Signal(bool)
    audio_toggled = Signal(bool)
    obs_requested = Signal()
    orientation_changed = Signal(str)  # "landscape" or "portrait"
    benchmarks_changed = Signal(bool, str, int)  # visible, gender, handicap
    auto_replay_toggled = Signal(bool)

    def __init__(self, *, camera_active: bool, nova_active: bool,
                 audio_active: bool = False,
                 auto_replay: bool = False,
                 current_orientation: str,
                 show_benchmarks: bool = False,
                 benchmark_gender: str = "male",
                 benchmark_handicap: int = 15,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(380)
        self.setMinimumHeight(300)
        self.setSizeGripEnabled(True)
        self.setModal(True)

        dialog_layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        dialog_layout.addWidget(scroll, stretch=1)

        contents = QWidget()
        layout = QVBoxLayout(contents)
        # Keep rows at their minimum sizes when the dialog is too short.
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        scroll.setWidget(contents)

        # ── Board section ──
        board_group = QGroupBox("Board")
        board_layout = QVBoxLayout(board_group)

        pair_row = QHBoxLayout()
        pair_row.addWidget(QLabel("Bluetooth pairing:"))
        pair_row.addStretch()
        self._pair_btn = QPushButton("Pair Board")
        self._pair_btn.clicked.connect(self.pair_requested.emit)
        pair_row.addWidget(self._pair_btn)
        board_layout.addLayout(pair_row)

        connect_row = QHBoxLayout()
        connect_row.addWidget(QLabel("Connection:"))
        connect_row.addStretch()
        self._connect_btn = QPushButton("Connect Board")
        self._connect_btn.clicked.connect(self.connect_requested.emit)
        connect_row.addWidget(self._connect_btn)
        board_layout.addLayout(connect_row)

        tare_row = QHBoxLayout()
        tare_row.addWidget(QLabel("Zero sensors:"))
        tare_row.addStretch()
        self._tare_btn = QPushButton("Tare")
        self._tare_btn.setToolTip("Zero the sensors (step off boards first)")
        self._tare_btn.clicked.connect(self.tare_requested.emit)
        tare_row.addWidget(self._tare_btn)
        board_layout.addLayout(tare_row)

        poweroff_row = QHBoxLayout()
        poweroff_row.addWidget(QLabel("Power off board:"))
        poweroff_row.addStretch()
        self._poweroff_btn = QPushButton("Power Off Board")
        self._poweroff_btn.setToolTip("Turn off the balance board to save batteries")
        self._poweroff_btn.clicked.connect(self.poweroff_requested.emit)
        poweroff_row.addWidget(self._poweroff_btn)
        board_layout.addLayout(poweroff_row)

        orient_row = QHBoxLayout()
        orient_row.addWidget(QLabel("Board orientation:"))
        orient_row.addStretch()
        self._orient_combo = QComboBox()
        self._orient_combo.addItem("Landscape (default)", "landscape")
        self._orient_combo.addItem("Portrait (rotated 90\u00b0)", "portrait")
        idx = self._orient_combo.findData(current_orientation)
        if idx >= 0:
            self._orient_combo.setCurrentIndex(idx)
        self._orient_combo.currentIndexChanged.connect(self._on_orient_change)
        orient_row.addWidget(self._orient_combo)
        board_layout.addLayout(orient_row)

        layout.addWidget(board_group)

        # ── Integrations section ──
        integ_group = QGroupBox("Integrations")
        integ_layout = QVBoxLayout(integ_group)

        cam_row = QHBoxLayout()
        cam_row.addWidget(QLabel("Camera:"))
        cam_row.addStretch()
        self._camera_btn = QPushButton(
            "Stop Camera" if camera_active else "Start Camera"
        )
        self._camera_btn.setCheckable(True)
        self._camera_btn.setChecked(camera_active)
        self._camera_btn.clicked.connect(self._on_camera)
        cam_row.addWidget(self._camera_btn)
        integ_layout.addLayout(cam_row)

        nova_row = QHBoxLayout()
        nova_row.addWidget(QLabel("Launch monitor:"))
        nova_row.addStretch()
        self._nova_btn = QPushButton(
            "Stop Nova" if nova_active else "Start Nova"
        )
        self._nova_btn.setCheckable(True)
        self._nova_btn.setChecked(nova_active)
        self._nova_btn.clicked.connect(self._on_nova)
        nova_row.addWidget(self._nova_btn)
        integ_layout.addLayout(nova_row)

        audio_row = QHBoxLayout()
        audio_row.addWidget(QLabel("Audio trigger:"))
        audio_row.addStretch()
        self._audio_btn = QPushButton(
            "Stop Audio" if audio_active else "Start Audio"
        )
        self._audio_btn.setCheckable(True)
        self._audio_btn.setChecked(audio_active)
        self._audio_btn.setToolTip(
            "Use microphone to detect club impact and auto-record swings"
        )
        self._audio_btn.clicked.connect(self._on_audio)
        audio_row.addWidget(self._audio_btn)
        integ_layout.addLayout(audio_row)

        obs_row = QHBoxLayout()
        obs_row.addWidget(QLabel("OBS overlay:"))
        obs_row.addStretch()
        self._obs_btn = QPushButton("Configure OBS")
        self._obs_btn.clicked.connect(self.obs_requested.emit)
        obs_row.addWidget(self._obs_btn)
        integ_layout.addLayout(obs_row)

        layout.addWidget(integ_group)

        # ── Replay section ──
        replay_group = QGroupBox("Replay")
        replay_layout = QVBoxLayout(replay_group)

        self._auto_replay_check = QCheckBox(
            "Auto-play new recordings from data folder"
        )
        self._auto_replay_check.setChecked(auto_replay)
        self._auto_replay_check.setToolTip(
            "Watch the data directory and automatically replay newly saved swings"
        )
        self._auto_replay_check.toggled.connect(self.auto_replay_toggled.emit)
        replay_layout.addWidget(self._auto_replay_check)

        layout.addWidget(replay_group)

        # ── Benchmarks section ──
        bench_group = QGroupBox("Tour Benchmarks")
        bench_layout = QVBoxLayout(bench_group)

        self._bench_check = QCheckBox("Show benchmark ranges on graphs")
        self._bench_check.setChecked(show_benchmarks)
        bench_layout.addWidget(self._bench_check)

        gender_row = QHBoxLayout()
        gender_row.addWidget(QLabel("Compare against:"))
        gender_row.addStretch()
        self._gender_combo = QComboBox()
        self._gender_combo.addItem("Male", "male")
        self._gender_combo.addItem("Female", "female")
        idx = self._gender_combo.findData(benchmark_gender)
        if idx >= 0:
            self._gender_combo.setCurrentIndex(idx)
        gender_row.addWidget(self._gender_combo)
        bench_layout.addLayout(gender_row)

        hcp_row = QHBoxLayout()
        hcp_row.addWidget(QLabel("Handicap:"))
        hcp_row.addStretch()
        self._hcp_spin = QSpinBox()
        self._hcp_spin.setRange(-5, 54)
        self._hcp_spin.setValue(benchmark_handicap)
        self._hcp_spin.setToolTip("Set to 0 for scratch, or -1 to compare against tour pros")
        hcp_row.addWidget(self._hcp_spin)
        bench_layout.addLayout(hcp_row)

        self._bench_check.toggled.connect(self._on_bench_changed)
        self._gender_combo.currentIndexChanged.connect(self._on_bench_changed)
        self._hcp_spin.valueChanged.connect(self._on_bench_changed)

        layout.addWidget(bench_group)

        # ── About section ──
        about_group = QGroupBox("About")
        about_layout = QVBoxLayout(about_group)

        from ..updater import current_version
        ver_row = QHBoxLayout()
        ver_row.addWidget(QLabel("Upstream version:"))
        ver_row.addStretch()
        ver_row.addWidget(QLabel(current_version()))
        credits = QLabel("SwingLab 1.2\nOriginal concept and software: Shanktuary\nContinued development: Stormtrail")
        credits.setWordWrap(True)
        about_layout.addWidget(credits)
        about_layout.addLayout(ver_row)

        # Identify the fork's checked-out revision separately from its upstream package version.
        from ..updater import development_revision
        revision = development_revision()
        if revision:
            build_row = QHBoxLayout()
            build_row.addWidget(QLabel("Local build:"))
            build_row.addStretch()
            build_row.addWidget(QLabel(revision))
            about_layout.addLayout(build_row)
        layout.addWidget(about_group)

        # Explore alternative views without connecting a physical board.
        preview = QPushButton("Visualization Preview…")
        preview.clicked.connect(self._open_visualization_preview)
        dialog_layout.addWidget(preview)

        # ── Close button ──
        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        dialog_layout.addLayout(close_row)

        self._apply_theme()
        self.ensurePolished()
        width = max(460, layout.minimumSize().width() +
                    dialog_layout.contentsMargins().left() +
                    dialog_layout.contentsMargins().right() +
                    scroll.verticalScrollBar().sizeHint().width())
        fit_dialog(self, width, 600)

    def _open_visualization_preview(self) -> None:
        from .visualization_gallery import VisualizationGallery
        VisualizationGallery(self).exec()

    def _apply_theme(self):
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
            f"QGroupBox {{ color: {t['text']}; border: 1px solid {t['border']};"
            f" border-radius: 4px; margin-top: 8px; padding-top: 16px; }}"
            f"QGroupBox::title {{ subcontrol-origin: margin;"
            f" left: 8px; padding: 0 4px; }}"
        )

    def _on_orient_change(self) -> None:
        val = self._orient_combo.currentData()
        self.orientation_changed.emit(val)

    def _on_camera(self, checked: bool) -> None:
        self._camera_btn.setText("Stop Camera" if checked else "Start Camera")
        self.camera_toggled.emit(checked)

    def _on_nova(self, checked: bool) -> None:
        self._nova_btn.setText("Stop Nova" if checked else "Start Nova")
        self.nova_toggled.emit(checked)

    def _on_audio(self, checked: bool) -> None:
        self._audio_btn.setText("Stop Audio" if checked else "Start Audio")
        self.audio_toggled.emit(checked)

    def _on_bench_changed(self) -> None:
        self.benchmarks_changed.emit(
            self._bench_check.isChecked(),
            self._gender_combo.currentData(),
            self._hcp_spin.value(),
        )
