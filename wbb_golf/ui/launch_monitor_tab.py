"""Launch Monitor tab displaying Nova shot data and history."""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
    QGridLayout, QListWidget,
)
from PyQt5.QtCore import Qt


class LaunchMonitorTab(QWidget):
    """Displays ball data, club data, and shot history from the Nova launch monitor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)

        # --- Left panel: connection status + data groups ---
        left = QVBoxLayout()

        self._status_label = QLabel("Launch monitor inactive")
        self._status_label.setStyleSheet(
            "font-size: 14px; color: gray; padding: 4px;"
        )
        left.addWidget(self._status_label)

        # Ball Data group
        ball_group = QGroupBox("Ball Data")
        ball_group.setStyleSheet(
            "QGroupBox { color: #66aaff; font-weight: bold; border: 1px solid #444; "
            "border-radius: 4px; margin-top: 8px; padding-top: 14px; } "
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; }"
        )
        ball_grid = QGridLayout()
        self._ball_labels: dict[str, QLabel] = {}
        ball_fields = [
            ("Speed", "mph"),
            ("VLA", "\u00b0"),
            ("HLA", "\u00b0"),
            ("Total Spin", "rpm"),
            ("Back Spin", "rpm"),
            ("Side Spin", "rpm"),
            ("Spin Axis", "\u00b0"),
        ]
        for row, (name, unit) in enumerate(ball_fields):
            lbl = QLabel(f"{name}:")
            lbl.setStyleSheet("color: #aaaaaa;")
            val = QLabel("--")
            val.setStyleSheet("color: white; font-weight: bold;")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            unit_lbl = QLabel(unit)
            unit_lbl.setStyleSheet("color: #666666; font-size: 11px;")
            ball_grid.addWidget(lbl, row, 0)
            ball_grid.addWidget(val, row, 1)
            ball_grid.addWidget(unit_lbl, row, 2)
            self._ball_labels[name] = val
        ball_group.setLayout(ball_grid)
        left.addWidget(ball_group)

        # Club Data group
        club_group = QGroupBox("Club Data")
        club_group.setStyleSheet(
            "QGroupBox { color: #ff6666; font-weight: bold; border: 1px solid #444; "
            "border-radius: 4px; margin-top: 8px; padding-top: 14px; } "
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; }"
        )
        club_grid = QGridLayout()
        self._club_labels: dict[str, QLabel] = {}
        club_fields = [
            ("Speed", "mph"),
            ("Path", "\u00b0"),
            ("Face to Target", "\u00b0"),
            ("Attack Angle", "\u00b0"),
            ("Loft", "\u00b0"),
            ("Lie", "\u00b0"),
            ("Smash Factor", ""),
        ]
        for row, (name, unit) in enumerate(club_fields):
            lbl = QLabel(f"{name}:")
            lbl.setStyleSheet("color: #aaaaaa;")
            val = QLabel("--")
            val.setStyleSheet("color: white; font-weight: bold;")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            unit_lbl = QLabel(unit)
            unit_lbl.setStyleSheet("color: #666666; font-size: 11px;")
            club_grid.addWidget(lbl, row, 0)
            club_grid.addWidget(val, row, 1)
            club_grid.addWidget(unit_lbl, row, 2)
            self._club_labels[name] = val
        club_group.setLayout(club_grid)
        left.addWidget(club_group)

        left.addStretch()
        layout.addLayout(left, stretch=1)

        # --- Right panel: shot history ---
        right = QVBoxLayout()
        history_label = QLabel("Shot History")
        history_label.setStyleSheet("color: gray; font-size: 12px; padding: 4px;")
        right.addWidget(history_label)

        self._history_list = QListWidget()
        self._history_list.setStyleSheet(
            "QListWidget { background: #2a2a2a; color: white; border: 1px solid #444; "
            "border-radius: 4px; } "
            "QListWidget::item { padding: 4px; border-bottom: 1px solid #333; }"
        )
        right.addWidget(self._history_list)
        layout.addLayout(right, stretch=1)

    def add_shot(self, shot) -> None:
        """Update current data display and prepend to history."""
        ball = shot.ball
        club = shot.club

        def fmt(val, decimals=1):
            if val is None:
                return "--"
            return f"{val:.{decimals}f}"

        # Ball data
        self._ball_labels["Speed"].setText(fmt(ball.speed))
        self._ball_labels["VLA"].setText(fmt(ball.vla))
        self._ball_labels["HLA"].setText(fmt(ball.hla))
        self._ball_labels["Total Spin"].setText(fmt(ball.total_spin, 0))
        self._ball_labels["Back Spin"].setText(fmt(ball.back_spin, 0))
        self._ball_labels["Side Spin"].setText(fmt(ball.side_spin, 0))
        self._ball_labels["Spin Axis"].setText(fmt(ball.spin_axis))

        # Club data
        self._club_labels["Speed"].setText(fmt(club.speed))
        self._club_labels["Path"].setText(fmt(club.path))
        self._club_labels["Face to Target"].setText(fmt(club.face_to_target))
        self._club_labels["Attack Angle"].setText(fmt(club.angle_of_attack))
        self._club_labels["Loft"].setText(fmt(club.loft))
        self._club_labels["Lie"].setText(fmt(club.lie))
        self._club_labels["Smash Factor"].setText(fmt(club.smash_factor, 2))

        # History (newest on top)
        speed_str = fmt(ball.speed) if ball.speed is not None else "?"
        spin_str = fmt(ball.total_spin, 0) if ball.total_spin is not None else "?"
        self._history_list.insertItem(
            0, f"#{shot.shot_number}  Speed: {speed_str}  Spin: {spin_str}"
        )

    def set_connection_status(self, connected: bool, text: str) -> None:
        """Update the connection status label."""
        color = "#00cc66" if connected else "gray"
        self._status_label.setText(text)
        self._status_label.setStyleSheet(f"font-size: 14px; color: {color}; padding: 4px;")

    def clear_data(self) -> None:
        """Reset all labels and history."""
        for lbl in self._ball_labels.values():
            lbl.setText("--")
        for lbl in self._club_labels.values():
            lbl.setText("--")
        self._history_list.clear()
        self._status_label.setText("Launch monitor inactive")
        self._status_label.setStyleSheet("font-size: 14px; color: gray; padding: 4px;")
