"""Local, explicitly mapped shot association and replay review."""

import csv
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from ..launch_monitor.trackman_association import build_report, write_association_report
from ..recording.recorder import get_data_dir
from .responsive_layout import scrollable_body, fit_dialog
from . import theme


class TrackmanAssociationDialog(QDialog):
    """Preview links from a normalized shot CSV to recorded impact events."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Offline Trackman Shot Association")
        self.resize(860, 620)
        self.setMinimumSize(560, 340)
        self.setSizeGripEnabled(True)
        self.selected_csv_path: str | None = None
        self._report: dict | None = None
        self._report_dir: Path | None = None

        dialog_layout = QVBoxLayout(self)
        layout = scrollable_body(dialog_layout)
        instructions = QLabel(
            "Choose an exported or normalized CSV with unique shot IDs and timestamps "
            "including a UTC offset. Native Trackman export formats await verification."
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        form = QFormLayout()
        self._shots_path = QLineEdit()
        self._shots_path.setReadOnly(True)
        choose_shots = QPushButton("Browse...")
        choose_shots.clicked.connect(self._choose_shots)
        row = QHBoxLayout()
        row.addWidget(self._shots_path, stretch=1)
        row.addWidget(choose_shots)
        form.addRow("Shot CSV", row)

        self._recordings_dir = QLineEdit(get_data_dir())
        self._recordings_dir.setReadOnly(True)
        choose_recordings = QPushButton("Browse...")
        choose_recordings.clicked.connect(self._choose_recordings)
        row = QHBoxLayout()
        row.addWidget(self._recordings_dir, stretch=1)
        row.addWidget(choose_recordings)
        form.addRow("Recording folder", row)

        self._id_column = QComboBox()
        self._time_column = QComboBox()
        form.addRow("Shot ID column", self._id_column)
        form.addRow("Timestamp column", self._time_column)
        self._event_source = QComboBox()
        self._event_source.addItem("Estimated pressure impact", "pressure_phase_estimate")
        self._event_source.addItem("Audio detection (includes latency)", "audio_threshold")
        self._event_source.addItem("Nova UDP receipt (delayed)", "nova_udp_receipt")
        form.addRow("Recording event", self._event_source)
        self._tolerance = QDoubleSpinBox()
        self._tolerance.setRange(0.001, 60.0)
        self._tolerance.setDecimals(3)
        self._tolerance.setValue(1.0)
        self._tolerance.setSuffix(" s")
        form.addRow("Match tolerance", self._tolerance)
        self._offset = QDoubleSpinBox()
        self._offset.setRange(-86400.0, 86400.0)
        self._offset.setDecimals(3)
        self._offset.setSuffix(" s")
        self._offset.setToolTip("Known time correction added to every imported shot timestamp")
        form.addRow("Known clock offset", self._offset)
        layout.addLayout(form)

        self._associate_btn = QPushButton("Find Associations")
        self._associate_btn.clicked.connect(self._associate)
        layout.addWidget(self._associate_btn)
        self._status = QLabel("Select a shot CSV to begin.")
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Shot ID", "Shot time (UTC)", "Status", "Recording", "Delta (s)", "Candidates"]
        )
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self._table.itemSelectionChanged.connect(self._show_selection)
        layout.addWidget(self._table, stretch=1)
        self._details = QPlainTextEdit()
        self._details.setReadOnly(True)
        self._details.setMaximumHeight(110)
        self._details.setPlaceholderText("Select a shot to inspect original fields and candidate events.")
        layout.addWidget(self._details)

        buttons = QHBoxLayout()
        self._save_btn = QPushButton("Save Report...")
        self._save_btn.clicked.connect(self._save)
        self._open_btn = QPushButton("Open Matched Swing")
        self._open_btn.clicked.connect(self._open_selected)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons.addWidget(self._save_btn)
        buttons.addWidget(self._open_btn)
        buttons.addStretch()
        buttons.addWidget(close)
        dialog_layout.addLayout(buttons)
        for control in (self._id_column, self._time_column, self._event_source):
            control.currentIndexChanged.connect(self._invalidate_report)
        self._tolerance.valueChanged.connect(self._invalidate_report)
        self._offset.valueChanged.connect(self._invalidate_report)
        self._invalidate_report()
        self.setPalette(theme.widget_palette())
        fit_dialog(self, 860, 620)

    def load_shot_file(self, path: str) -> None:
        with Path(path).open("r", encoding="utf-8-sig", newline="") as source:
            headers = next(csv.reader(source), [])
        if len(headers) < 2 or len(headers) != len(set(headers)):
            raise ValueError("CSV must have at least two unique column headers")
        self._shots_path.setText(path)
        for combo, default in ((self._id_column, "shot_id"), (self._time_column, "shot_utc")):
            combo.clear()
            combo.addItem("Select a column", "")
            for name in headers:
                combo.addItem(name, name)
            index = combo.findData(default)
            combo.setCurrentIndex(max(0, index))
        self._invalidate_report()
        self._status.setText("Select the shot ID and timestamp columns, then find associations.")

    def _choose_shots(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open Shot CSV", "", "CSV files (*.csv)")
        if path:
            try:
                self.load_shot_file(path)
            except (OSError, ValueError, csv.Error) as exc:
                self._invalidate_report()
                self._status.setText(f"Import failed: {exc}")

    def _choose_recordings(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Recordings", self._recordings_dir.text())
        if path:
            self._recordings_dir.setText(path)
            self._invalidate_report()

    def _invalidate_report(self, *_args) -> None:
        self._report = None
        self._report_dir = None
        self._table.setRowCount(0)
        self._details.clear()
        self._save_btn.setEnabled(False)
        self._open_btn.setEnabled(False)
        self._associate_btn.setEnabled(
            bool(self._shots_path.text() and self._id_column.currentData()
                 and self._time_column.currentData()
                 and self._id_column.currentData() != self._time_column.currentData())
        )
        self._status.setText("Select input columns and find associations.")

    def _associate(self) -> None:
        self._invalidate_report()
        if not self._associate_btn.isEnabled():
            return
        directory = Path(self._recordings_dir.text())
        try:
            report = build_report(
                self._shots_path.text(), directory,
                id_column=self._id_column.currentData(), timestamp_column=self._time_column.currentData(),
                event_source=self._event_source.currentData(),
                tolerance_seconds=self._tolerance.value(), clock_offset_seconds=self._offset.value(),
            )
        except (OSError, ValueError, OverflowError, csv.Error) as exc:
            self._status.setText(f"Association failed: {exc}")
            return
        self._report = report
        self._report_dir = directory
        self._table.setRowCount(len(report["associations"]))
        for index, result in enumerate(report["associations"]):
            match = result["match"]
            values = [
                result["shot_id"], result["shot_utc"], result["status"].title(),
                match["recording_file"] if match else "",
                f"{match['delta_seconds']:+.3f}" if match else "",
                str(len(result["candidates"])),
            ]
            for column, value in enumerate(values):
                self._table.setItem(index, column, QTableWidgetItem(value))
        counts = report["counts"]
        self._status.setText(
            f"{counts['matched']} matched, {counts['ambiguous']} ambiguous, "
            f"{counts['unmatched']} unmatched; {len(report['recordings_skipped'])} recordings skipped."
        )
        self._save_btn.setEnabled(True)
        if report["associations"]:
            self._table.selectRow(0)

    def _selected_result(self) -> dict | None:
        row = self._table.currentRow()
        if self._report is not None and 0 <= row < len(self._report["associations"]):
            return self._report["associations"][row]
        return None

    def _show_selection(self) -> None:
        selected = self._selected_result()
        self._open_btn.setEnabled(bool(selected and selected["match"]))
        if selected is None:
            self._details.clear()
            return
        fields = [f"{key}: {value}" for key, value in selected["source_fields"].items()]
        candidates = [
            f"{c['recording_file']}  {c['event_utc']}  {c['delta_seconds']:+.3f} s"
            for c in selected["candidates"]
        ]
        self._details.setPlainText("\n".join(fields + ["Candidate events:"] + candidates))

    def _open_selected(self) -> None:
        result = self._selected_result()
        if result and result["match"] and self._report_dir is not None:
            path = self._report_dir / result["match"]["recording_file"]
            if path.is_file():
                self.selected_csv_path = str(path)
                self.accept()
            else:
                self._status.setText("Matched recording no longer exists.")

    def _save(self) -> None:
        if self._report is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Association Report", "", "JSON files (*.json)")
        if path:
            if not Path(path).suffix:
                path += ".json"
            try:
                write_association_report(self._report, path)
                self._status.setText(f"Saved {path}")
            except (OSError, ValueError) as exc:
                self._status.setText(f"Could not save report: {exc}")
