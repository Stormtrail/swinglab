"""Launch Monitor tab displaying Nova shot data and history."""

import os

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
    QGridLayout, QListWidget, QListWidgetItem, QPushButton,
)
from PySide6.QtCore import Qt, Signal

from . import theme
from ..recording.recorder import get_data_dir


_USER_ROLE_TAG = Qt.UserRole  # stores timestamp tag string on list items


class LaunchMonitorTab(QWidget):
    """Displays ball data, club data, and shot history from the Nova launch monitor."""

    replay_requested = Signal(str)  # emits CSV path
    nova_connect_requested = Signal(bool)  # True=start, False=stop

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)

        # --- Left panel: connection status + data groups ---
        left = QVBoxLayout()

        # Connection row: status + connect button
        conn_row = QHBoxLayout()
        self._status_label = QLabel("Launch monitor inactive")
        conn_row.addWidget(self._status_label, stretch=1)

        self._connect_btn = QPushButton("Connect Nova")
        self._connect_btn.setMinimumWidth(120)
        self._connect_btn.setStyleSheet(
            "background: #22aa44; color: white; padding: 6px 14px;"
            " font-weight: bold; border-radius: 4px;"
        )
        self._connect_btn.clicked.connect(self._on_connect_clicked)
        conn_row.addWidget(self._connect_btn)
        left.addLayout(conn_row)

        # Ball Data group
        self._ball_group = QGroupBox("Ball Data")
        ball_grid = QGridLayout()
        self._ball_labels: dict[str, QLabel] = {}
        self._field_name_labels: list[QLabel] = []
        self._unit_labels: list[QLabel] = []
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
            self._field_name_labels.append(lbl)
            val = QLabel("--")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            unit_lbl = QLabel(unit)
            self._unit_labels.append(unit_lbl)
            ball_grid.addWidget(lbl, row, 0)
            ball_grid.addWidget(val, row, 1)
            ball_grid.addWidget(unit_lbl, row, 2)
            self._ball_labels[name] = val
        self._ball_group.setLayout(ball_grid)
        left.addWidget(self._ball_group)

        # Club Data group
        self._club_group = QGroupBox("Club Data")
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
            self._field_name_labels.append(lbl)
            val = QLabel("--")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            unit_lbl = QLabel(unit)
            self._unit_labels.append(unit_lbl)
            club_grid.addWidget(lbl, row, 0)
            club_grid.addWidget(val, row, 1)
            club_grid.addWidget(unit_lbl, row, 2)
            self._club_labels[name] = val
        self._club_group.setLayout(club_grid)
        left.addWidget(self._club_group)

        left.addStretch()
        layout.addLayout(left, stretch=1)

        # --- Right panel: shot history ---
        right = QVBoxLayout()
        self._history_label = QLabel("Shot History")
        right.addWidget(self._history_label)

        self._history_list = QListWidget()
        self._history_list.itemDoubleClicked.connect(self._on_shot_double_click)
        right.addWidget(self._history_list)
        layout.addLayout(right, stretch=1)

        self._connected = False
        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def add_shot(self, shot, recording_tag: str | None = None) -> None:
        """Update current data display and prepend to history.

        If *recording_tag* is provided the history item becomes clickable
        for replay (double-click opens the matching swing CSV).
        """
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
        label = f"#{shot.shot_number}  Speed: {speed_str}  Spin: {spin_str}"
        if recording_tag:
            label += "  \u25b6"  # ▶ indicator that replay is available
        item = QListWidgetItem(label)
        if recording_tag:
            item.setData(_USER_ROLE_TAG, recording_tag)
            item.setToolTip("Double-click to replay this swing")
        self._history_list.insertItem(0, item)

    def tag_last_shot(self, recording_tag: str) -> None:
        """Retroactively tag the most recent history item with a recording tag.

        Used by auto-trigger: the shot arrives before the recorder starts,
        so the tag is applied after recording begins.
        """
        if self._history_list.count() == 0:
            return
        item = self._history_list.item(0)
        if item.data(_USER_ROLE_TAG):
            return  # already tagged
        item.setData(_USER_ROLE_TAG, recording_tag)
        item.setText(item.text() + "  \u25b6")
        item.setToolTip("Double-click to replay this swing")

    def _on_shot_double_click(self, item: QListWidgetItem) -> None:
        tag = item.data(_USER_ROLE_TAG)
        if not tag:
            return
        csv_path = os.path.join(get_data_dir(), f"swing_{tag}.csv")
        if os.path.isfile(csv_path):
            self.replay_requested.emit(csv_path)

    def _on_connect_clicked(self) -> None:
        start = not self._connected
        self.nova_connect_requested.emit(start)

    def set_connection_status(self, connected: bool, text: str) -> None:
        """Update the connection status label and toggle the connect button."""
        self._connected = connected
        self._status_label.setText(text)
        color = "#00cc66" if connected else theme.current_theme()["text_muted"]
        self._status_label.setStyleSheet(f"font-size: 14px; color: {color}; padding: 4px;")
        if connected:
            self._connect_btn.setText("Disconnect")
            self._connect_btn.setStyleSheet(
                "background: #aa3333; color: white; padding: 6px 14px;"
                " font-weight: bold; border-radius: 4px;"
            )
        else:
            self._connect_btn.setText("Connect Nova")
            self._connect_btn.setStyleSheet(
                "background: #22aa44; color: white; padding: 6px 14px;"
                " font-weight: bold; border-radius: 4px;"
            )

    def clear_data(self) -> None:
        """Reset all labels and history."""
        for lbl in self._ball_labels.values():
            lbl.setText("--")
        for lbl in self._club_labels.values():
            lbl.setText("--")
        self._history_list.clear()
        self._connected = False
        self._status_label.setText("Launch monitor inactive")
        self.apply_theme()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        status_color = "#00cc66" if self._connected else t["text_muted"]
        self._status_label.setStyleSheet(
            f"font-size: 14px; color: {status_color}; padding: 4px;"
        )
        def _group_style(accent: str) -> str:
            return (
                f"QGroupBox {{ color: {accent}; font-weight: bold; border: 1px solid {t['border']}; "
                f"border-radius: 4px; margin-top: 8px; padding-top: 14px; }} "
                f"QGroupBox::title {{ subcontrol-origin: margin; left: 8px; }}"
            )
        self._ball_group.setStyleSheet(_group_style("#66aaff"))
        self._club_group.setStyleSheet(_group_style("#ff6666"))
        for lbl in self._field_name_labels:
            lbl.setStyleSheet(f"color: {t['text_secondary']};")
        for val in list(self._ball_labels.values()) + list(self._club_labels.values()):
            val.setStyleSheet(f"color: {t['text']}; font-weight: bold;")
        for lbl in self._unit_labels:
            lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px;")
        self._history_label.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 12px; padding: 4px;"
        )
        self._history_list.setStyleSheet(
            f"QListWidget {{ background: {t['surface']}; color: {t['text']}; "
            f"border: 1px solid {t['border']}; border-radius: 4px; }} "
            f"QListWidget::item {{ padding: 4px; border-bottom: 1px solid {t['border']}; }}"
        )
