"""Shot library dialog — browse recorded swings with launch monitor data."""

import json
import os
from datetime import datetime

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import Qt

from . import theme
from .responsive_layout import FlowLayout, fit_dialog
from ..recording.recorder import get_data_dir


def _fmt(val, unit="", decimals=1):
    """Format a numeric value for display, or '—' if None."""
    if val is None:
        return "—"
    return f"{val:.{decimals}f}{unit}"


def _scan_shots(data_dir: str) -> list[dict]:
    """Scan data directory for recordings that have companion shot JSON files.

    Returns a list of dicts sorted newest-first with keys:
        csv_path, shots_path, timestamp_tag, date_str, shots (list of raw dicts)
    """
    results = []
    if not os.path.isdir(data_dir):
        return results

    for fname in os.listdir(data_dir):
        if not fname.endswith("_shots.json"):
            continue
        shots_path = os.path.join(data_dir, fname)
        # Derive the CSV path from the shots filename
        # swing_YYYYMMDD_HHMMSS_shots.json → swing_YYYYMMDD_HHMMSS.csv
        tag = fname.replace("_shots.json", "").replace("swing_", "")
        csv_name = f"swing_{tag}.csv"
        csv_path = os.path.join(data_dir, csv_name)
        if not os.path.isfile(csv_path):
            continue

        try:
            with open(shots_path, "r") as f:
                shots = json.load(f)
            if not isinstance(shots, list) or not shots:
                continue
        except (json.JSONDecodeError, OSError):
            continue

        # Parse date from tag
        try:
            dt = datetime.strptime(tag[:15], "%Y%m%d_%H%M%S")
            date_str = dt.strftime("%b %d, %Y  %I:%M %p")
        except ValueError:
            date_str = tag

        results.append({
            "csv_path": csv_path,
            "shots_path": shots_path,
            "timestamp_tag": tag,
            "date_str": date_str,
            "shots": shots,
        })

    # Sort newest first
    # Include force-only recordings, not just Nova companions.
    known = {entry["csv_path"] for entry in results}
    from ..recording.review import review_path
    for fname in os.listdir(data_dir):
        if not fname.startswith("swing_") or not fname.endswith(".csv"):
            continue
        csv_path = os.path.join(data_dir, fname)
        if csv_path in known:
            continue
        tag = fname[len("swing_"):-len(".csv")]
        results.append({"csv_path": csv_path, "shots_path": None,
                        "timestamp_tag": tag, "date_str": tag, "shots": []})
    for entry in results:
        try:
            entry["reference"] = json.loads(review_path(entry["csv_path"]).read_text(encoding="utf-8")).get("reference") is True
        except (OSError, ValueError, AttributeError):
            entry["reference"] = False
    results.sort(key=lambda r: r["timestamp_tag"], reverse=True)
    return results


class ShotLibraryDialog(QDialog):
    """Browse recorded swings that have launch monitor data."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Shot Library")
        self.setMinimumSize(520, 300)
        self.setModal(True)

        self._selected_csv: str | None = None
        self._entries = _scan_shots(get_data_dir())

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        header = QLabel("Select a shot to replay")
        header.setStyleSheet("font-size: 15px; font-weight: bold; padding: 4px;")
        layout.addWidget(header)

        # Table
        columns = [
            "Date", "Ball Speed", "Club Speed", "Spin", "Launch", "Smash",
            "Club Path", "Face",
        ]
        self._table = QTableWidget(len(self._entries), len(columns))
        self._table.setHorizontalHeaderLabels(columns)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self._table.doubleClicked.connect(self._on_double_click)

        for row, entry in enumerate(self._entries):
            # Use the first non-heartbeat shot for display
            shot = None
            for s in entry["shots"]:
                opts = s.get("ShotDataOptions", {})
                if not opts.get("IsHeartBeat", False):
                    shot = s
                    break
            if shot is None:
                shot = entry["shots"][0] if entry["shots"] else {}

            ball = shot.get("BallData", {})
            club = shot.get("ClubData", {})

            values = [
                ("★ " if entry["reference"] else "") + entry["date_str"],
                _fmt(ball.get("Speed"), " mph", 1),
                _fmt(club.get("Speed"), " mph", 1),
                _fmt(ball.get("TotalSpin"), " rpm", 0),
                _fmt(ball.get("VLA"), "°", 1),
                _fmt(club.get("SmashFactor"), "", 2),
                _fmt(club.get("Path"), "°", 1),
                _fmt(club.get("FaceToTarget"), "°", 1),
            ]

            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                self._table.setItem(row, col, item)

        layout.addWidget(self._table, stretch=1)

        if not self._entries:
            empty = QLabel(
                "No recordings found. Capture a swing to see it here."
            )
            empty.setAlignment(Qt.AlignCenter)
            empty.setWordWrap(True)
            empty.setStyleSheet("color: gray; padding: 20px;")
            layout.addWidget(empty)

        # Buttons
        btn_row = FlowLayout(margin=0)
        trackman_btn = QPushButton("Associate Trackman CSV...")
        trackman_btn.clicked.connect(self._open_trackman)
        btn_row.addWidget(trackman_btn)

        compare_btn = QPushButton("Compare recordings…")
        compare_btn.clicked.connect(self._open_comparison)
        btn_row.addWidget(compare_btn)

        browse_btn = QPushButton("Browse CSV...")
        browse_btn.setToolTip("Open a CSV file directly")
        browse_btn.clicked.connect(self.reject)  # caller handles fallback
        self._browse_btn = browse_btn
        btn_row.addWidget(browse_btn)

        open_btn = QPushButton("Open")
        open_btn.setDefault(True)
        open_btn.clicked.connect(self._on_open)
        btn_row.addWidget(open_btn)
        layout.addLayout(btn_row)

        self._apply_theme()
        fit_dialog(self, 860, 520)

        # Select first row by default
        if self._entries:
            self._table.selectRow(0)

    @property
    def selected_csv_path(self) -> str | None:
        return self._selected_csv

    @property
    def browse_requested(self) -> bool:
        """True if the user clicked 'Browse CSV...' instead of selecting a shot."""
        return self.result() == QDialog.Rejected

    def _open_comparison(self):
        from .comparison_dialog import ComparisonDialog
        row = self._table.currentRow()
        current = self._entries[row]["csv_path"] if 0 <= row < len(self._entries) else None
        ComparisonDialog(self, current).exec()

    def _open_trackman(self) -> None:
        from .trackman_association_dialog import TrackmanAssociationDialog
        dialog = TrackmanAssociationDialog(self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_csv_path:
            self._selected_csv = dialog.selected_csv_path
            self.accept()

    def _on_open(self) -> None:
        row = self._table.currentRow()
        if 0 <= row < len(self._entries):
            self._selected_csv = self._entries[row]["csv_path"]
            self.accept()

    def _on_double_click(self, index) -> None:
        row = index.row()
        if 0 <= row < len(self._entries):
            self._selected_csv = self._entries[row]["csv_path"]
            self.accept()

    def _apply_theme(self):
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
            f"QTableWidget {{ background: {t['panel_bg']}; color: {t['text']};"
            f" gridline-color: {t['border']}; }}"
            f"QHeaderView::section {{ background: {t['button_bg']};"
            f" color: {t['text']}; padding: 4px; border: 1px solid {t['border']}; }}"
        )
