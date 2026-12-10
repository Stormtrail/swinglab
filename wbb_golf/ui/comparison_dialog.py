"""Inspect and compare recordings without prescriptive scoring."""
from pathlib import Path
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QSlider, QFileDialog, QCheckBox, QMessageBox, QScrollArea, QWidget, QTableWidget, QTableWidgetItem,
)
from ..recording.review import RecordingReview, CHECKPOINTS, consistency_range
from ..recording.recorder import get_data_dir
from ..processing.cop import InvalidCoPSample
from .responsive_layout import FlowLayout, fit_dialog
from . import theme


METRICS = [
    ("Left load %", "pct_left"), ("Right load %", "pct_right"),
    ("Front load %", "pct_front"), ("Back load %", "pct_back"),
    ("Total load (kg)", "total_kg"), ("CoP lateral (mm)", "cop_x"),
    ("CoP front/back (mm)", "cop_y"), ("CoP spatial path", "path"),
]


class ComparisonDialog(QDialog):
    def __init__(self, parent=None, current=None):
        super().__init__(parent)
        self.setWindowTitle("SwingLab 1.2 — Compare Recordings")
        self.setMinimumSize(540, 360)
        self.setPalette(theme.widget_palette())
        self.current = self.reference = None
        self.group = []
        self._busy = False
        root = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        header = FlowLayout(margin=0)
        self.current_button = QPushButton("Open current…")
        self.reference_button = QPushButton("Open reference…")
        self.group_button = QPushButton("Optional range…")
        self.favorite = QCheckBox("Mark current as reference")
        for button in (self.current_button, self.reference_button, self.group_button, self.favorite):
            header.addWidget(button)
        layout.addLayout(header)
        self.names = QLabel("Choose recordings (raw CSV files are never changed).")
        self.names.setWordWrap(True)
        layout.addWidget(self.names)
        choices = FlowLayout(margin=0)
        self.metric = QComboBox()
        for label, key in METRICS:
            self.metric.addItem(label, key)
        self.alignment = QComboBox()
        for label, key in (("Elapsed time", "elapsed"), ("Manual impact", "impact"), ("Manual phases", "phase")):
            self.alignment.addItem(label, key)
        choices.addWidget(self.metric)
        choices.addWidget(self.alignment)
        layout.addLayout(choices)
        self.plot = pg.PlotWidget()
        self.plot.setMinimumHeight(210)
        self.plot.addLegend()
        self.plot.setBackground(theme.current_theme()["plot_bg"])
        for axis in ("left", "bottom"):
            self.plot.getAxis(axis).setTextPen(theme.current_theme()["plot_fg"])
        layout.addWidget(self.plot)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.checkpoint_table = QTableWidget(5, 3)
        self.checkpoint_table.setHorizontalHeaderLabels(["Checkpoint", "Current L/R", "Reference L/R"])
        self.checkpoint_table.verticalHeader().hide()
        self.checkpoint_table.setMinimumHeight(160)
        self.checkpoint_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.checkpoint_table)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName("Recorded sample")
        layout.addWidget(self.slider)
        points = FlowLayout(margin=0)
        self.checkpoint = QComboBox()
        self.checkpoint.addItems(CHECKPOINTS)
        self.subject = QComboBox()
        self.subject.addItems(["Current", "Reference"])
        mark = QPushButton("Set checkpoint here")
        jump = QPushButton("Jump to checkpoint")
        for control in (self.subject, self.checkpoint, mark, jump):
            points.addWidget(control)
        layout.addLayout(points)
        self.sample_info = QLabel("No recording selected.")
        self.sample_info.setWordWrap(True)
        layout.addWidget(self.sample_info)
        self.snapshot = QLabel("Timestamped camera image unavailable")
        self.snapshot.setAlignment(Qt.AlignCenter)
        self.snapshot.setMinimumHeight(100)
        layout.addWidget(self.snapshot)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        root.addWidget(close)
        self.current_button.clicked.connect(lambda: self.choose("current"))
        self.reference_button.clicked.connect(lambda: self.choose("reference"))
        self.group_button.clicked.connect(self.choose_group)
        self.favorite.toggled.connect(self.mark_reference)
        self.metric.currentIndexChanged.connect(self.refresh)
        self.alignment.currentIndexChanged.connect(self.refresh)
        self.slider.valueChanged.connect(self.show_sample)
        self.subject.currentIndexChanged.connect(self.reset_slider)
        mark.clicked.connect(self.set_checkpoint)
        jump.clicked.connect(self.jump)
        if current:
            self.open_recording("current", current)
        fit_dialog(self, 1040, 820)

    def choose(self, which):
        path, _ = QFileDialog.getOpenFileName(self, "Choose recording", get_data_dir(), "SwingLab recordings (swing_*.csv);;CSV (*.csv)")
        if path:
            self.open_recording(which, path)

    def open_recording(self, which, path):
        try:
            setattr(self, which, RecordingReview.load(path))
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Could not read recording", str(exc))
            return
        self._busy = True
        self.favorite.setChecked(bool(self.current and self.current.reference))
        self._busy = False
        self.names.setText(f"Current: {self.current.path.name if self.current else '—'} | Reference: {self.reference.path.name if self.reference else '—'}")
        self.subject.setCurrentIndex(0 if which == "current" else 1)
        self.reset_slider()
        self.refresh()

    def choose_group(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Optional descriptive range", get_data_dir(), "SwingLab recordings (swing_*.csv)")
        if paths:
            try:
                self.group = [RecordingReview.load(path) for path in paths]
            except (OSError, ValueError, KeyError) as exc:
                QMessageBox.warning(self, "Could not read range", str(exc))
                return
            self.refresh()

    def mark_reference(self, checked):
        if not self._busy and self.current:
            self.current.reference = checked
            self.current.save()

    def selected(self):
        return self.current if self.subject.currentIndex() == 0 else self.reference

    def reset_slider(self):
        review = self.selected()
        self.slider.setRange(0, len(review.samples) - 1 if review else 0)
        self.slider.setValue(0)
        self.show_sample()

    def set_checkpoint(self):
        review = self.selected()
        if review:
            review.set_checkpoint(self.checkpoint.currentText(), self.slider.value())
            self.refresh()
            self.show_sample()

    def jump(self):
        review = self.selected()
        if review and self.checkpoint.currentText() in review.checkpoints:
            self.slider.setValue(review.checkpoints[self.checkpoint.currentText()])

    def show_sample(self):
        review = self.selected()
        if not review:
            self.sample_info.setText('No recording selected.')
            self.snapshot.clear()
            self.snapshot.setText('Timestamped camera image unavailable')
            return
        i = self.slider.value()
        sample = review.samples[i]
        details = f"Sample {i+1}/{len(review.samples)} • {sample.timestamp-review.samples[0].timestamp:.3f} s"
        if isinstance(sample, InvalidCoPSample):
            details += f" • unavailable: {sample.reason}"
        else:
            details += f" • Left {sample.pct_left:.1f}% | Right {sample.pct_right:.1f}% | Front {sample.pct_front:.1f}% | Back {sample.pct_back:.1f}%"
        marked = ", ".join(name for name, index in review.checkpoints.items() if index == i)
        self.sample_info.setText(details + (f" • {marked}" if marked else ""))
        self.snapshot.clear()
        frame = review.video_at(i)
        if frame:
            try:
                import cv2
                path, index, delta = frame
                cap = cv2.VideoCapture(str(path))
                try:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                    ok, image = cap.read()
                finally:
                    cap.release()
                if ok:
                    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                    q = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format_RGB888)
                    self.snapshot.setPixmap(QPixmap.fromImage(q.copy()).scaled(320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    self.snapshot.setToolTip(f"Nearest recorded frame, offset {delta*1000:.0f} ms")
                    return
            except (ImportError, OSError, ValueError):
                pass
        self.snapshot.setText("Timestamped camera image unavailable")

    def refresh(self):
        for row, name in enumerate(CHECKPOINTS):
            self.checkpoint_table.setItem(row, 0, QTableWidgetItem(name))
            for col, review in enumerate((self.current, self.reference), 1):
                text = "—"
                if review and name in review.checkpoints:
                    sample = review.samples[review.checkpoints[name]]
                    text = "Unavailable" if isinstance(sample, InvalidCoPSample) else f"{sample.pct_left:.0f}% / {sample.pct_right:.0f}%"
                self.checkpoint_table.setItem(row, col, QTableWidgetItem(text))
        self.plot.clear()
        key = self.metric.currentData()
        align = self.alignment.currentData()
        self.plot.setLabel("left", self.metric.currentText() if key != "path" else "CoP front/back (mm)")
        self.plot.setLabel("bottom", "CoP lateral (mm)" if key == "path" else ("Checkpoint index (0–4)" if align == "phase" else "Time (s)"))
        try:
            for label, review, color, style in (("Current", self.current, "#4f9ce8", Qt.SolidLine), ("Reference", self.reference, "#e19a42", Qt.DashLine)):
                if review:
                    x = review.values("cop_x") if key == "path" else review.axis(align)
                    y = review.values("cop_y" if key == "path" else key)
                    # Represent time gaps rather than connect unsupported samples.
                    gaps = np.r_[False, np.diff([s.timestamp for s in review.samples]) > .1]
                    connect = np.ones(len(y), dtype=bool)
                    if len(y) > 1:
                        connect[:-1] = np.isfinite(x[:-1]) & np.isfinite(x[1:]) & np.isfinite(y[:-1]) & np.isfinite(y[1:]) & ~gaps[1:]
                    connect[-1] = False
                    self.plot.plot(x, y, pen=pg.mkPen(color, width=2, style=style), name=label, connect=connect)
            if self.group and key != "path":
                axes = [r.axis(align) for r in self.group]
                low = max(np.nanmin(a) for a in axes)
                high = min(np.nanmax(a) for a in axes)
                if high > low:
                    grid = np.linspace(low, high, 300)
                    lo, hi = consistency_range(self.group, key, align, grid)
                    a = self.plot.plot(grid, lo, pen=pg.mkPen("#888888", width=1), connect="finite")
                    b = self.plot.plot(grid, hi, pen=pg.mkPen("#888888", width=1), connect="finite")
                    self.plot.addItem(pg.FillBetweenItem(a,b, brush=pg.mkBrush(150, 150, 150, 45)))
            self.info.setText(f"Descriptive range: {len(self.group)} selected recordings. No swing grades or targets. Manual checkpoints only.")
        except ValueError as exc:
            self.info.setText(str(exc))
