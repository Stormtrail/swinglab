"""Synchronized, explicitly synthetic preview of all visualization options."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QScrollArea, QWidget, QGridLayout, QLabel, QComboBox, QPushButton
from ..board.simulator import SimulatorBackend
from ..processing.cop import CoPCalculator
from ..processing.swing import SwingDetector
from .visual_registry import VISUALS, feed_visual
from .responsive_layout import FlowLayout, fit_dialog
from . import theme


class VisualizationGallery(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SwingLab 1.2 — Visualization Preview")
        self.setMinimumSize(520, 300)
        self.setPalette(theme.widget_palette())
        layout = QVBoxLayout(self)
        info = QLabel("Illustrative simulator data only. All panels receive the same sample; no reference targets or measured golfer data.")
        info.setWordWrap(True)
        layout.addWidget(info)
        controls = FlowLayout(margin=0)
        self.profile = QComboBox()
        self.profile.addItems(SimulatorBackend.PROFILES)
        self.profile.setCurrentText("driver")
        self.profile.setAccessibleName("Simulated swing")
        controls.addWidget(self.profile)
        self.speed = QComboBox()
        for text, value in [("0.25×", .25), ("0.5×", .5), ("1×", 1.), ("2×", 2.)]:
            self.speed.addItem(text, value)
        self.speed.setCurrentIndex(2)
        self.speed.setAccessibleName("Preview playback speed")
        controls.addWidget(self.speed)
        self.pause = QPushButton("Pause")
        controls.addWidget(self.pause)
        reset = QPushButton("Restart")
        controls.addWidget(reset)
        close = QPushButton("Close")
        controls.addWidget(close)
        layout.addLayout(controls)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        self.widgets = {}
        for i, (key, spec) in enumerate(VISUALS.items()):
            card = QWidget()
            box = QVBoxLayout(card)
            title = QLabel(spec.label)
            title.setWordWrap(True)
            box.addWidget(title)
            description = QLabel(spec.description)
            description.setWordWrap(True)
            box.addWidget(description)
            widget = spec.create()
            widget.setMinimumHeight(145)
            box.addWidget(widget, 1)
            self.widgets[key] = widget
            grid.addWidget(card, i // 2, i % 2)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.advance)
        self.index = 0
        self.accumulator = 0.0
        self.profile.currentTextChanged.connect(self.restart)
        self.pause.clicked.connect(self.toggle_pause)
        reset.clicked.connect(self.restart)
        close.clicked.connect(self.accept)
        self.restart()
        self.timer.start()
        fit_dialog(self, 1120, 790)

    def restart(self, *_):
        self.backend = SimulatorBackend(profile=self.profile.currentText())
        self.calc = CoPCalculator()
        self.detector = SwingDetector()
        self.index = 0
        self.accumulator = 0
        for widget in self.widgets.values():
            widget.clear_data()
        self.advance()

    def toggle_pause(self):
        if self.timer.isActive():
            self.timer.stop()
            self.pause.setText("Resume")
        else:
            self.timer.start()
            self.pause.setText("Pause")

    def advance(self):
        self.accumulator += 4 * self.speed.currentData()
        count = int(self.accumulator)
        self.accumulator -= count
        sample = None
        for _ in range(count):
            sample = self.calc.compute(self.backend.reading_at(self.index))
            self.index += 1
            if sample is not None:
                phase = self.detector.update(sample)
        if sample is not None:
            sample.force_bw = sample.total_kg / self.backend.bodyweight_kg
            for key, widget in self.widgets.items():
                feed_visual(widget, key, sample, phase)

    def done(self, result):
        self.timer.stop()
        super().done(result)
