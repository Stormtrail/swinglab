"""Weight distribution bar chart and readout widget."""

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton
from PySide6.QtCore import Qt, Signal

from ..processing.cop import CoPSample
from . import theme


class WeightBarsWidget(QWidget):
    """Displays 4-corner weights, L/R/F/B percentages, force %BW, swing phase,
    balance-point speed, and stance width."""

    close_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # Header row with title + close button
        header_row = QHBoxLayout()
        self._header_label = QLabel("Detailed Metrics")
        header_row.addWidget(self._header_label)
        header_row.addStretch()
        self._close_btn = QPushButton("Close")
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.clicked.connect(self._on_close)
        header_row.addWidget(self._close_btn)
        layout.addLayout(header_row)

        layout.addSpacing(4)

        # Total weight (shows %BW when calibrated, raw kg as fallback)
        self._total_label = QLabel("Total: --%")
        layout.addWidget(self._total_label)

        # Swing phase
        self._phase_label = QLabel("Phase: --")
        self._phase_label.setStyleSheet("font-size: 14px; color: #00cc66;")
        layout.addWidget(self._phase_label)

        # Speed readout
        self._speed_label = QLabel("Speed: -- mm/s")
        self._speed_label.setStyleSheet("font-size: 14px; color: #00cc66;")
        layout.addWidget(self._speed_label)

        # Stance width readout
        self._stance_label = QLabel("Stance: not calibrated")
        self._stance_label.setStyleSheet("font-size: 14px; color: gray;")
        layout.addWidget(self._stance_label)

        # Compression readout
        self._compression_label = QLabel("Compression: --")
        layout.addWidget(self._compression_label)

        # Force angle readout
        self._angle_label = QLabel("Angle: --")
        layout.addWidget(self._angle_label)

        # Rotational torque readout
        self._torque_label = QLabel("Torque: -- N\u00b7m")
        self._torque_label.setStyleSheet("font-size: 14px; color: #00cc66;")
        layout.addWidget(self._torque_label)

        # Calibration instruction label (hidden by default)
        self._calib_label = QLabel("")
        self._calib_label.setStyleSheet("font-size: 13px; color: #ffcc00; font-style: italic;")
        self._calib_label.setWordWrap(True)
        self._calib_label.hide()
        layout.addWidget(self._calib_label)

        layout.addSpacing(10)

        # L/R distribution
        lr_layout = QHBoxLayout()
        self._left_label = QLabel("L: --")
        self._left_label.setStyleSheet("color: #66aaff;")
        self._right_label = QLabel("R: --")
        self._right_label.setStyleSheet("color: #ff6666;")
        self._lr_bar = QProgressBar()
        self._lr_bar.setRange(0, 100)
        self._lr_bar.setTextVisible(False)
        self._lr_bar.setFixedHeight(20)
        self._lr_bar.setStyleSheet(
            "QProgressBar { background: #ff6666; border: 1px solid #444; border-radius: 3px; }"
            "QProgressBar::chunk { background: #66aaff; }"
        )
        lr_layout.addWidget(self._left_label)
        lr_layout.addWidget(self._lr_bar, stretch=1)
        lr_layout.addWidget(self._right_label)
        layout.addLayout(lr_layout)

        # F/B distribution
        fb_layout = QHBoxLayout()
        self._front_label = QLabel("F: --")
        self._front_label.setStyleSheet("color: #ffcc00;")
        self._back_label = QLabel("B: --")
        self._back_label.setStyleSheet("color: #aa66ff;")
        self._fb_bar = QProgressBar()
        self._fb_bar.setRange(0, 100)
        self._fb_bar.setTextVisible(False)
        self._fb_bar.setFixedHeight(20)
        self._fb_bar.setStyleSheet(
            "QProgressBar { background: #aa66ff; border: 1px solid #444; border-radius: 3px; }"
            "QProgressBar::chunk { background: #ffcc00; }"
        )
        fb_layout.addWidget(self._front_label)
        fb_layout.addWidget(self._fb_bar, stretch=1)
        fb_layout.addWidget(self._back_label)
        layout.addLayout(fb_layout)

        layout.addSpacing(10)

        # Corner bars
        corner_label = QLabel("Corner Loads")
        layout.addWidget(corner_label)

        self._corner_bars: dict[str, tuple[QLabel, QProgressBar]] = {}
        for name, color in [("TL", "#66aaff"), ("TR", "#ff6666"),
                            ("BL", "#66aaff"), ("BR", "#ff6666")]:
            row = QHBoxLayout()
            lbl = QLabel(f"{name}: --")
            lbl.setFixedWidth(80)
            lbl.setStyleSheet(f"color: {color};")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(14)
            bar.setStyleSheet(
                f"QProgressBar {{ background: #333; border: none; border-radius: 2px; }}"
                f"QProgressBar::chunk {{ background: {color}; }}"
            )
            row.addWidget(lbl)
            row.addWidget(bar, stretch=1)
            layout.addLayout(row)
            self._corner_bars[name] = (lbl, bar)

        layout.addSpacing(10)

        # Per-foot pressure estimation
        foot_label = QLabel("Per-Foot Pressure")
        layout.addWidget(foot_label)

        # Left foot: percentage + front/back bar
        left_foot_row = QHBoxLayout()
        self._left_foot_label = QLabel("Left: --%")
        self._left_foot_label.setFixedWidth(100)
        self._left_foot_label.setStyleSheet("color: #66aaff;")
        self._left_foot_front_label = QLabel("F: --")
        self._left_foot_front_label.setStyleSheet("color: #66aaff; font-size: 11px;")
        self._left_foot_bar = QProgressBar()
        self._left_foot_bar.setRange(0, 100)
        self._left_foot_bar.setTextVisible(False)
        self._left_foot_bar.setFixedHeight(14)
        self._left_foot_bar.setStyleSheet(
            "QProgressBar { background: #333; border: 1px solid #444; border-radius: 2px; }"
            "QProgressBar::chunk { background: #66aaff; }"
        )
        self._left_foot_back_label = QLabel("B: --")
        self._left_foot_back_label.setStyleSheet("color: #66aaff; font-size: 11px;")
        left_foot_row.addWidget(self._left_foot_label)
        left_foot_row.addWidget(self._left_foot_front_label)
        left_foot_row.addWidget(self._left_foot_bar, stretch=1)
        left_foot_row.addWidget(self._left_foot_back_label)
        layout.addLayout(left_foot_row)

        # Right foot: percentage + front/back bar
        right_foot_row = QHBoxLayout()
        self._right_foot_label = QLabel("Right: --%")
        self._right_foot_label.setFixedWidth(100)
        self._right_foot_label.setStyleSheet("color: #ff6666;")
        self._right_foot_front_label = QLabel("F: --")
        self._right_foot_front_label.setStyleSheet("color: #ff6666; font-size: 11px;")
        self._right_foot_bar = QProgressBar()
        self._right_foot_bar.setRange(0, 100)
        self._right_foot_bar.setTextVisible(False)
        self._right_foot_bar.setFixedHeight(14)
        self._right_foot_bar.setStyleSheet(
            "QProgressBar { background: #333; border: 1px solid #444; border-radius: 2px; }"
            "QProgressBar::chunk { background: #ff6666; }"
        )
        self._right_foot_back_label = QLabel("B: --")
        self._right_foot_back_label.setStyleSheet("color: #ff6666; font-size: 11px;")
        right_foot_row.addWidget(self._right_foot_label)
        right_foot_row.addWidget(self._right_foot_front_label)
        right_foot_row.addWidget(self._right_foot_bar, stretch=1)
        right_foot_row.addWidget(self._right_foot_back_label)
        layout.addLayout(right_foot_row)

        # --- Last Shot section (hidden until first Nova shot) ---
        self._last_shot_section = QWidget()
        shot_layout = QVBoxLayout(self._last_shot_section)
        shot_layout.setContentsMargins(0, 0, 0, 0)

        shot_header = QLabel("Last Shot")
        shot_layout.addWidget(shot_header)

        self._shot_ball_speed = QLabel("Ball: -- mph")
        self._shot_ball_speed.setStyleSheet("font-size: 14px; color: #66aaff;")
        shot_layout.addWidget(self._shot_ball_speed)

        self._shot_spin = QLabel("Spin: -- rpm")
        self._shot_spin.setStyleSheet("font-size: 14px; color: #66aaff;")
        shot_layout.addWidget(self._shot_spin)

        self._shot_club_speed = QLabel("Club: -- mph")
        self._shot_club_speed.setStyleSheet("font-size: 14px; color: #ff6666;")
        shot_layout.addWidget(self._shot_club_speed)

        self._last_shot_section.hide()
        layout.addWidget(self._last_shot_section)

        layout.addStretch()

        self._section_labels = [corner_label, foot_label, shot_header]
        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self._header_label.setStyleSheet(
            f"font-size: 13px; font-weight: bold; color: {t['text_secondary']};"
        )
        self._close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_muted']}; border: none;"
            f" font-size: 12px; padding: 4px 8px; }}"
            f"QPushButton:hover {{ color: {t['text']}; }}"
        )
        self._total_label.setStyleSheet(
            f"font-size: 18px; font-weight: bold; color: {t['text']};"
        )
        self._compression_label.setStyleSheet(
            f"font-size: 14px; color: {t['text_secondary']};"
        )
        self._angle_label.setStyleSheet(
            f"font-size: 14px; color: {t['text_secondary']};"
        )
        for lbl in self._section_labels:
            lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 12px;")

    def update_data(self, sample: CoPSample) -> None:
        """Update all readouts from a single CoPSample."""
        if sample.force_bw > 0:
            self._total_label.setText(f"Force: {sample.force_bw * 100:.0f}% BW")
        else:
            self._total_label.setText("Force: --% BW")

        self._left_label.setText(f"L: {sample.pct_left:.0f}%")
        self._right_label.setText(f"R: {sample.pct_right:.0f}%")
        self._lr_bar.setValue(int(sample.pct_left))

        self._front_label.setText(f"F: {sample.pct_front:.0f}%")
        self._back_label.setText(f"B: {sample.pct_back:.0f}%")
        self._fb_bar.setValue(int(sample.pct_front))

        # Corner bars — normalize to max corner value
        corners = {
            "TL": sample.raw.top_left,
            "TR": sample.raw.top_right,
            "BL": sample.raw.bottom_left,
            "BR": sample.raw.bottom_right,
        }
        max_val = max(corners.values(), default=1)
        if max_val < 1:
            max_val = 1
        for name, val in corners.items():
            lbl, bar = self._corner_bars[name]
            lbl.setText(f"{name}: {val:.1f}")
            bar.setValue(int(100 * val / max_val))

        # Per-foot pressure (percentage of total force)
        self._left_foot_label.setText(f"Left: {sample.pct_left:.0f}%")
        self._left_foot_front_label.setText(f"F: {sample.left_pct_front:.0f}%")
        self._left_foot_back_label.setText(f"B: {sample.left_pct_back:.0f}%")
        self._left_foot_bar.setValue(int(sample.left_pct_front))

        self._right_foot_label.setText(f"Right: {sample.pct_right:.0f}%")
        self._right_foot_front_label.setText(f"F: {sample.right_pct_front:.0f}%")
        self._right_foot_back_label.setText(f"B: {sample.right_pct_back:.0f}%")
        self._right_foot_bar.setValue(int(sample.right_pct_front))

    def set_phase(self, phase_name: str) -> None:
        self._phase_label.setText(f"Phase: {phase_name}")

    def set_speed(self, speed: float) -> None:
        """Update the speed readout with color coding."""
        if speed < 100:
            color = "#00cc66"  # green
        elif speed < 300:
            color = "#cccc00"  # yellow
        else:
            color = "#cc3333"  # red
        self._speed_label.setText(f"Speed: {speed:.0f} mm/s")
        self._speed_label.setStyleSheet(f"font-size: 14px; color: {theme.readable_color(color, theme.current_theme()['panel_bg'])};")

    def set_stance(self, width_mm: float | None) -> None:
        """Update the stance width readout."""
        if width_mm is None:
            self._stance_label.setText("Stance: not calibrated")
            self._stance_label.setStyleSheet("font-size: 14px; color: gray;")
        else:
            self._stance_label.setText(f"Stance: {width_mm:.0f} mm")
            self._stance_label.setStyleSheet("font-size: 14px; color: #00cc66;")

    def set_compression(self, ratio: float) -> None:
        """Update the compression strength readout with color coding."""
        if ratio < 1.2:
            color = "#00cc66"  # green
        elif ratio < 1.5:
            color = "#cccc00"  # yellow
        else:
            color = "#cc3333"  # red
        self._compression_label.setText(f"Compression: {ratio:.2f}x")
        self._compression_label.setStyleSheet(f"font-size: 14px; color: {theme.readable_color(color, theme.current_theme()['panel_bg'])};")

    def set_compression_angle(self, angle_deg: float) -> None:
        """Update the force angle readout."""
        self._angle_label.setText(f"Angle: {angle_deg:.0f}\u00b0")

    def set_torque(self, torque_nm: float) -> None:
        """Update the torque readout with color coding."""
        abs_t = abs(torque_nm)
        if abs_t < 5:
            color = "#00cc66"  # green
        elif abs_t < 15:
            color = "#cccc00"  # yellow
        else:
            color = "#cc3333"  # red
        self._torque_label.setText(f"Torque: {torque_nm:+.1f} N\u00b7m")
        self._torque_label.setStyleSheet(f"font-size: 14px; color: {theme.readable_color(color, theme.current_theme()['panel_bg'])};")

    def set_last_shot(self, shot) -> None:
        """Update the compact last-shot summary from a NovaShot."""
        ball = shot.ball
        club = shot.club

        speed_text = f"Ball: {ball.speed:.1f} mph" if ball.speed is not None else "Ball: -- mph"
        spin_text = f"Spin: {ball.total_spin:.0f} rpm" if ball.total_spin is not None else "Spin: -- rpm"
        club_text = f"Club: {club.speed:.1f} mph" if club.speed is not None else "Club: -- mph"

        self._shot_ball_speed.setText(speed_text)
        self._shot_spin.setText(spin_text)
        self._shot_club_speed.setText(club_text)
        self._last_shot_section.show()

    def set_calibration_instruction(self, text: str) -> None:
        """Show/hide the calibration instruction label."""
        if text:
            self._calib_label.setText(text)
            self._calib_label.show()
        else:
            self._calib_label.hide()

    def _on_close(self) -> None:
        self.close_requested.emit()
