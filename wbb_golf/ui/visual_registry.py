"""Registry and reusable selector for observational visualization widgets."""
from dataclasses import dataclass
from typing import Callable
from PySide6.QtWidgets import QWidget, QVBoxLayout, QComboBox, QStackedWidget
from PySide6.QtCore import Signal
from .pressure_line import PressureLineWidget
from .heat_map import HeatMapWidget
from .balance_trace import BalanceTraceWidget
from .pressure_dist import PressureDistWidget
from .alternative_visuals import FootLoadWidget, QuadrantLoadWidget, VerticalLoadWidget


@dataclass(frozen=True)
class VisualSpec:
    label: str
    description: str
    create: Callable[[], QWidget]
    uses_phase: bool = False


VISUALS = {
    "pressure_map": VisualSpec("Pressure Map", "Combined pressure trail and grouped foot positions.", PressureLineWidget, True),
    "heat_distribution": VisualSpec("Heat Map — Distribution", "Interpolated corner contribution on a fixed 0–100% scale.", HeatMapWidget),
    "heat_loading": VisualSpec("Heat Map — Loading", "Interpolated corner loading on a fixed 0–50 kg scale.", lambda: HeatMapWidget(mode="loading")),
    "balance": VisualSpec("Balance Trace", "Front/back load estimate under each foot.", BalanceTraceWidget),
    "pressure": VisualSpec("Pressure Distribution", "Left/right shares of total load over time.", PressureDistWidget),
    "foot_load": VisualSpec("Foot Load Indicators", "Immediate share of vertical load under each foot.", FootLoadWidget),
    "quadrants": VisualSpec("Quadrant Load", "Four grouped sensor regions, displayed without interpolation.", QuadrantLoadWidget),
    "vertical": VisualSpec("Vertical Load Curve", "Combined vertical load over time.", VerticalLoadWidget),
}

CLASSIC = {"lop": "pressure_map", "heatmap": "heat_distribution", "balance": "balance", "pressure": "pressure"}

def feed_visual(widget, key, sample, phase):
    if VISUALS[key].uses_phase:
        widget.update(sample, phase)
    else:
        widget.update(sample)


class VisualPanel(QWidget):
    selection_changed = Signal(str)

    def __init__(self, default, original=None):
        super().__init__()
        self.default = default
        self._widgets = {}
        self._last = None
        self._last_timestamp = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.selector = QComboBox()
        self.selector.setAccessibleName("Visualization")
        for key, spec in VISUALS.items():
            self.selector.addItem(spec.label, key)
        layout.addWidget(self.selector)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        if original is not None:
            self._widgets[default] = original
            self.stack.addWidget(original)
        self.selector.currentIndexChanged.connect(self._switch)
        self.select(default)
        self._switch()

    @property
    def key(self):
        return self.selector.currentData()

    def select(self, key):
        index = self.selector.findData(key)
        self.selector.setCurrentIndex(index if index >= 0 else self.selector.findData(self.default))

    def _switch(self):
        key = self.key
        if key not in self._widgets:
            widget = VISUALS[key].create()
            self._widgets[key] = widget
            self.stack.addWidget(widget)
        self.selector.setToolTip(VISUALS[key].description)
        self.stack.setCurrentWidget(self._widgets[key])
        if self._last and key not in ("pressure_map", "balance", "pressure", "vertical"):
            feed_visual(self._widgets[key], key, *self._last)
        self.selection_changed.emit(key)

    def update_sample(self, sample, phase):
        if self._last_timestamp is not None:
            if sample.timestamp < self._last_timestamp:
                self.clear_data()
            elif sample.timestamp - self._last_timestamp > .1:
                self.mark_gap(self._last_timestamp + .1)
        self._last_timestamp = sample.timestamp
        self._last = (sample, phase)
        # Existing views retain history while hidden; each alternative is created
        # lazily so selecting another view does not create a second data source.
        for key, widget in self._widgets.items():
            feed_visual(widget, key, sample, phase)

    def mark_gap(self, timestamp):
        self._last = None
        self._last_timestamp = timestamp
        for widget in self._widgets.values():
            if hasattr(widget, "mark_gap"):
                widget.mark_gap(timestamp)
            else:
                # Spatial trails and instantaneous readouts must not bridge
                # invalid data or continue displaying a stale pressure map.
                widget.clear_data()

    def clear_data(self):
        self._last = None
        self._last_timestamp = None
        for widget in self._widgets.values():
            widget.clear_data()
