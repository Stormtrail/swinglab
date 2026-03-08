"""PyQtGraph widget showing phase-colored CoP trace on a board outline."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from ..board.base import BOARD_WIDTH, BOARD_LENGTH
from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from . import theme


# Phase → RGBA color
_PHASE_COLORS = {
    SwingPhase.IDLE: (128, 128, 128),       # gray
    SwingPhase.ADDRESS: (0, 220, 220),      # cyan
    SwingPhase.BACKSWING: (255, 165, 0),    # orange
    SwingPhase.TRANSITION: (255, 255, 0),   # yellow
    SwingPhase.DOWNSWING: (255, 50, 50),    # red
    SwingPhase.IMPACT: (255, 0, 0),         # bright red
    SwingPhase.FOLLOW_THROUGH: (0, 220, 80),# green
}


class CoPPlotWidget(pg.PlotWidget):
    """Real-time CoP visualization on a board outline with phase-colored trail."""

    TRAIL_SECONDS = 2.0
    TRAIL_MAX_POINTS = 200

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setAspectLocked(True)
        self.setLabel("bottom", "Left-Right", units="mm")
        self.setLabel("left", "Back-Front", units="mm")

        hw = BOARD_WIDTH / 2
        hl = BOARD_LENGTH / 2
        margin = 30
        self.setXRange(-hw - margin, hw + margin)
        self.setYRange(-hl - margin, hl + margin)

        # Board outline
        self._board_rect = pg.PlotDataItem(
            [-hw, hw, hw, -hw, -hw],
            [-hl, -hl, hl, hl, -hl],
            pen=pg.mkPen("w", width=2),
        )
        self.addItem(self._board_rect)

        # Crosshairs at center
        self._hline = pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen("w", width=0.5, style=Qt.DashLine))
        self._vline = pg.InfiniteLine(pos=0, angle=90, pen=pg.mkPen("w", width=0.5, style=Qt.DashLine))
        self.addItem(self._hline)
        self.addItem(self._vline)

        # Corner labels
        self._corner_labels = []
        for label, x, y in [("TL", -hw + 20, hl - 15), ("TR", hw - 35, hl - 15),
                             ("BL", -hw + 20, -hl + 5), ("BR", hw - 35, -hl + 5)]:
            text = pg.TextItem(label, color="gray")
            text.setPos(x, y)
            self.addItem(text)
            self._corner_labels.append(text)

        # CoP trail (phase-colored dots)
        self._trail = pg.ScatterPlotItem(size=4, pen=None)
        self.addItem(self._trail)

        # Current CoP dot
        self._dot = pg.ScatterPlotItem(
            size=14, pen=pg.mkPen("w", width=2), brush=pg.mkBrush(0, 255, 100, 200)
        )
        self.addItem(self._dot)

        self._xs: list[float] = []
        self._ys: list[float] = []
        self._ts: list[float] = []
        self._phases: list[SwingPhase] = []

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def update(self, sample: CoPSample, phase: SwingPhase) -> None:
        """Add a new CoP sample with its phase and refresh the display."""
        self._xs.append(sample.cop_x)
        self._ys.append(sample.cop_y)
        self._ts.append(sample.timestamp)
        self._phases.append(phase)

        # Trim old points
        cutoff = sample.timestamp - self.TRAIL_SECONDS
        while self._ts and self._ts[0] < cutoff:
            self._xs.pop(0)
            self._ys.pop(0)
            self._ts.pop(0)
            self._phases.pop(0)

        # Also cap total points
        while len(self._ts) > self.TRAIL_MAX_POINTS:
            self._xs.pop(0)
            self._ys.pop(0)
            self._ts.pop(0)
            self._phases.pop(0)

        if not self.isVisible():
            return

        n = len(self._xs)
        if n == 0:
            return

        # Trail with phase-based colors and fading alpha
        alphas = np.linspace(30, 180, n, dtype=int)
        brushes = []
        for i, phase in enumerate(self._phases):
            r, g, b = _PHASE_COLORS.get(phase, (128, 128, 128))
            brushes.append(pg.mkBrush(r, g, b, int(alphas[i])))
        self._trail.setData(self._xs, self._ys, brush=brushes)

        # Current dot
        self._dot.setData([self._xs[-1]], [self._ys[-1]])

    def clear_trail(self) -> None:
        self._xs.clear()
        self._ys.clear()
        self._ts.clear()
        self._phases.clear()
        self._trail.clear()
        self._dot.clear()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setBackground(t["plot_bg"])
        self.setTitle("Pressure Trace", color=t["plot_fg"])
        fg_pen = pg.mkPen(t["plot_fg"], width=2)
        grid_pen = pg.mkPen(t["plot_fg"], width=0.5, style=Qt.DashLine)
        self._board_rect.setPen(fg_pen)
        self._hline.setPen(grid_pen)
        self._vline.setPen(grid_pen)
        self._dot.setPen(pg.mkPen(t["plot_fg"], width=2))
