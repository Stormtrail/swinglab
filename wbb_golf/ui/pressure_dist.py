"""Left/Right pressure distribution over time."""

import pyqtgraph as pg
from PySide6.QtCore import Qt

from ..processing.cop import CoPSample
from . import theme


class PressureDistWidget(pg.PlotWidget):
    """Two scrolling lines showing left% and right% weight distribution over time."""

    WINDOW_SECONDS = 10.0
    MAX_POINTS = 600

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLabel("bottom", "Time", units="s")
        self.setLabel("left", "Weight", units="%")
        self.setYRange(0, 100)

        # 50% reference line
        self._ref_line = pg.InfiniteLine(pos=50, angle=0, pen=pg.mkPen("w", width=0.5, style=Qt.DashLine))
        self.addItem(self._ref_line)

        self._left_line = self.plot(pen=pg.mkPen("#66aaff", width=2), name="Left %")
        self._right_line = self.plot(pen=pg.mkPen("#ff6666", width=2), name="Right %")
        self.addLegend(offset=(10, 10))

        self._times: list[float] = []
        self._left_pct: list[float] = []
        self._right_pct: list[float] = []
        self._t0: float | None = None

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def update(self, sample: CoPSample) -> None:
        if self._t0 is None:
            self._t0 = sample.timestamp

        t = sample.timestamp - self._t0
        self._times.append(t)
        self._left_pct.append(sample.pct_left)
        self._right_pct.append(sample.pct_right)

        # Trim to window
        cutoff = t - self.WINDOW_SECONDS
        while self._times and self._times[0] < cutoff:
            self._times.pop(0)
            self._left_pct.pop(0)
            self._right_pct.pop(0)
        while len(self._times) > self.MAX_POINTS:
            self._times.pop(0)
            self._left_pct.pop(0)
            self._right_pct.pop(0)

        if not self.isVisible():
            return

        self._left_line.setData(self._times, self._left_pct)
        self._right_line.setData(self._times, self._right_pct)

    def clear_data(self) -> None:
        self._times.clear()
        self._left_pct.clear()
        self._right_pct.clear()
        self._t0 = None
        self._left_line.clear()
        self._right_line.clear()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setBackground(t["plot_bg"])
        self.setTitle("Pressure Distribution (L/R %)", color=t["plot_fg"])
        self._ref_line.setPen(pg.mkPen(t["plot_grid"], width=0.5, style=Qt.DashLine))
