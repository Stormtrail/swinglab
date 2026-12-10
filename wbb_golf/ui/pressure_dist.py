"""Left/Right pressure distribution over time."""

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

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

        # Benchmark range bands (shaded regions showing tour/reference ranges)
        # Impact zone: where lead foot weight should be at impact
        self._bench_impact_band = pg.LinearRegionItem(
            values=[72, 84], orientation='horizontal', movable=False,
            brush=pg.mkBrush(0, 200, 100, 25),
            pen=pg.mkPen(None),
        )
        self._bench_impact_band.setZValue(-10)
        self._bench_impact_label = pg.TextItem("Tour impact", color=(0, 200, 100, 80), anchor=(1, 1))
        self._bench_impact_label.setPos(0, 84)
        self.addItem(self._bench_impact_band)
        self.addItem(self._bench_impact_label)

        # Backswing zone: trail foot weight at top of backswing
        self._bench_backswing_band = pg.LinearRegionItem(
            values=[57, 67], orientation='horizontal', movable=False,
            brush=pg.mkBrush(255, 165, 0, 20),
            pen=pg.mkPen(None),
        )
        self._bench_backswing_band.setZValue(-10)
        self._bench_backswing_label = pg.TextItem("Tour backswing", color=(255, 165, 0, 80), anchor=(1, 1))
        self._bench_backswing_label.setPos(0, 67)
        self.addItem(self._bench_backswing_band)
        self.addItem(self._bench_backswing_label)

        self._benchmarks_visible = False
        self._set_benchmarks_visible(False)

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

        self._left_line.setData(self._times, self._left_pct, connect='finite')
        self._right_line.setData(self._times, self._right_pct, connect='finite')

        # Keep benchmark labels at right edge of visible area
        if self._benchmarks_visible and self._times:
            right_edge = self._times[-1]
            self._bench_impact_label.setPos(right_edge, self._bench_impact_band.getRegion()[1])
            self._bench_backswing_label.setPos(right_edge, self._bench_backswing_band.getRegion()[1])

    def set_benchmarks_visible(self, visible: bool) -> None:
        """Toggle tour benchmark range bands on/off."""
        self._benchmarks_visible = visible
        self._set_benchmarks_visible(visible)

    def set_benchmark_ranges(self, impact_lo: float, impact_hi: float,
                             backswing_lo: float, backswing_hi: float,
                             label: str = "Tour") -> None:
        """Update the benchmark band positions from loaded data."""
        self._bench_impact_band.setRegion([impact_lo, impact_hi])
        self._bench_backswing_band.setRegion([backswing_lo, backswing_hi])
        self._bench_impact_label.setText(f"{label} impact")
        self._bench_backswing_label.setText(f"{label} backswing")
        self._bench_impact_label.setPos(0, impact_hi)
        self._bench_backswing_label.setPos(0, backswing_hi)

    def _set_benchmarks_visible(self, visible: bool) -> None:
        self._bench_impact_band.setVisible(visible)
        self._bench_impact_label.setVisible(visible)
        self._bench_backswing_band.setVisible(visible)
        self._bench_backswing_label.setVisible(visible)

    def mark_gap(self, timestamp):
        if self._t0 is None:
            self._t0 = timestamp
        t = timestamp - self._t0
        if self._times and t < self._times[-1]:
            self.clear_data()
            self._t0 = timestamp
            t = 0.0
        self._times.append(t)
        self._left_pct.append(float("nan"))
        self._right_pct.append(float("nan"))
        while len(self._times) > self.MAX_POINTS or (self._times and self._times[0] < t - self.WINDOW_SECONDS):
            self._times.pop(0)
            self._left_pct.pop(0)
            self._right_pct.pop(0)
        if self.isVisible():
            self._left_line.setData(self._times, self._left_pct, connect="finite")
            self._right_line.setData(self._times, self._right_pct, connect="finite")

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
        for axis_name in ("bottom", "left"):
            axis = self.getAxis(axis_name)
            axis.setTextPen(t["plot_fg"])
            axis.setPen(t["text_secondary"])
        self.setTitle("Pressure Distribution (L/R %)", color=t["plot_fg"])
        self._ref_line.setPen(pg.mkPen(t["plot_grid"], width=0.5, style=Qt.DashLine))
