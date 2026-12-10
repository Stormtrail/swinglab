"""Per-foot front/back balance trace over time."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from ..board.base import BOARD_LENGTH
from ..processing.cop import CoPSample
from . import theme


class BalanceTraceWidget(pg.PlotWidget):
    """Two scrolling lines showing per-foot CoP_y (front/back balance) over time.

    Left foot CoP_y is computed from TL/BL sensors.
    Right foot CoP_y is computed from TR/BR sensors.
    """

    WINDOW_SECONDS = 10.0
    MAX_POINTS = 600

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLabel("bottom", "Time", units="s")
        self.setLabel("left", "CoP Y", units="mm")

        hl = BOARD_LENGTH / 2
        self.setYRange(-hl, hl)
        self._zero_line = pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen("w", width=0.5, style=Qt.PenStyle.DashLine))
        self.addItem(self._zero_line)

        self._left_line = self.plot(pen=pg.mkPen("#66aaff", width=2), name="Left foot")
        self._right_line = self.plot(pen=pg.mkPen("#ff6666", width=2), name="Right foot")
        self.addLegend(offset=(10, 10))

        self._times: list[float] = []
        self._left_y: list[float] = []
        self._right_y: list[float] = []
        self._t0: float | None = None

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def update(self, sample: CoPSample) -> None:
        if self._t0 is None:
            self._t0 = sample.timestamp

        t = sample.timestamp - self._t0

        # Per-foot CoP_y from raw sensors
        tl = sample.raw.top_left
        bl = sample.raw.bottom_left
        tr = sample.raw.top_right
        br = sample.raw.bottom_right

        left_total = tl + bl
        right_total = tr + br
        hl = BOARD_LENGTH / 2

        left_cop_y = hl * (tl - bl) / left_total if left_total > 1 else 0.0
        right_cop_y = hl * (tr - br) / right_total if right_total > 1 else 0.0

        self._times.append(t)
        self._left_y.append(left_cop_y)
        self._right_y.append(right_cop_y)

        # Trim to window
        cutoff = t - self.WINDOW_SECONDS
        while self._times and self._times[0] < cutoff:
            self._times.pop(0)
            self._left_y.pop(0)
            self._right_y.pop(0)
        while len(self._times) > self.MAX_POINTS:
            self._times.pop(0)
            self._left_y.pop(0)
            self._right_y.pop(0)

        if not self.isVisible():
            return

        self._left_line.setData(self._times, self._left_y, connect='finite')
        self._right_line.setData(self._times, self._right_y, connect='finite')

    def mark_gap(self, timestamp):
        if self._t0 is None:
            self._t0 = timestamp
        t = timestamp - self._t0
        if self._times and t < self._times[-1]:
            self.clear_data()
            self._t0 = timestamp
            t = 0.0
        self._times.append(t)
        self._left_y.append(float("nan"))
        self._right_y.append(float("nan"))
        while len(self._times) > self.MAX_POINTS or (self._times and self._times[0] < t - self.WINDOW_SECONDS):
            self._times.pop(0)
            self._left_y.pop(0)
            self._right_y.pop(0)
        if self.isVisible():
            self._left_line.setData(self._times, self._left_y, connect="finite")
            self._right_line.setData(self._times, self._right_y, connect="finite")

    def clear_data(self) -> None:
        self._times.clear()
        self._left_y.clear()
        self._right_y.clear()
        self._t0 = None
        self._left_line.clear()
        self._right_line.clear()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setBackground(t["plot_bg"])
        for axis_name in ("bottom", "left"):
            axis = self.getAxis(axis_name)
            axis.setTextPen(t["plot_fg"])
            axis.setPen(t["text_secondary"])
        self.setTitle("Balance Trace (per-foot front/back)", color=t["plot_fg"])
        self._zero_line.setPen(pg.mkPen(t["plot_grid"], width=0.5, style=Qt.PenStyle.DashLine))
