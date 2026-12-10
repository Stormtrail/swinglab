"""Combined Line of Pressure + Pressure Trace visualization.

Shows foot outlines with per-foot CoP dots, the line of pressure between them,
L/R weight percentages, and a phase-colored CoP trail overlaid on the board.
"""

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from ..board.base import BOARD_WIDTH, BOARD_LENGTH
from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from . import theme


# Simple foot outline points (normalized 0-1, will be scaled)
# Left foot — toes pointing up (+y), heel at bottom (-y)
_FOOT_OUTLINE = [
    # heel
    (0.35, 0.0), (0.25, 0.05), (0.20, 0.15), (0.20, 0.30),
    # arch (left side)
    (0.22, 0.40), (0.25, 0.50), (0.22, 0.60),
    # ball of foot
    (0.18, 0.70), (0.15, 0.78), (0.18, 0.82),
    # toes
    (0.22, 0.88), (0.28, 0.93), (0.35, 0.96), (0.42, 0.98),
    (0.50, 0.97), (0.57, 0.93), (0.62, 0.88),
    # ball of foot (right side)
    (0.68, 0.82), (0.72, 0.75), (0.70, 0.68),
    # outer edge
    (0.72, 0.55), (0.73, 0.40), (0.72, 0.30),
    # heel (right side)
    (0.68, 0.15), (0.62, 0.05), (0.55, 0.0),
    # close
    (0.35, 0.0),
]

# Phase → RGB color for CoP trail
_PHASE_COLORS = {
    SwingPhase.IDLE: (128, 128, 128),
    SwingPhase.ADDRESS: (0, 220, 220),
    SwingPhase.BACKSWING: (255, 165, 0),
    SwingPhase.TRANSITION: (255, 255, 0),
    SwingPhase.DOWNSWING: (255, 50, 50),
    SwingPhase.IMPACT: (255, 0, 0),
    SwingPhase.FOLLOW_THROUGH: (0, 220, 80),
}


def _make_foot_coords(center_x: float, foot_width: float, foot_height: float,
                       mirror: bool = False):
    """Scale foot outline around a center position. Mirror for right foot."""
    xs, ys = [], []
    for fx, fy in _FOOT_OUTLINE:
        x = (fx - 0.5) * foot_width
        if mirror:
            x = -x
        xs.append(center_x + x)
        ys.append((fy - 0.5) * foot_height)
    return xs, ys


class PressureLineWidget(pg.PlotWidget):
    """Combined Line of Pressure + phase-colored CoP trace.

    Shows:
    - Two foot outlines with per-foot CoP dots
    - Dashed line of pressure connecting per-foot CoP points
    - LoP angle readout
    - L/R weight percentages
    - Phase-colored CoP trail (last 2 seconds) overlaid on the board
    - Current CoP position dot
    """

    TRAIL_SECONDS = 2.0
    TRAIL_MAX_POINTS = 200

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAspectLocked(True)
        self.hideAxis("bottom")
        self.hideAxis("left")

        hw = BOARD_WIDTH / 2
        hl = BOARD_LENGTH / 2
        margin = 60
        self.setXRange(-hw - margin, hw + margin)
        self.setYRange(-hl - margin, hl + margin)

        # Foot outline dimensions (scaled to board)
        foot_w = BOARD_WIDTH * 0.30
        foot_h = BOARD_LENGTH * 0.85
        left_cx = -hw / 2
        right_cx = hw / 2

        # Draw foot outlines
        lx, ly = _make_foot_coords(left_cx, foot_w, foot_h, mirror=True)
        self._left_foot = pg.PlotDataItem(lx, ly,
            pen=pg.mkPen(color=(180, 180, 200, 100), width=2))
        self.addItem(self._left_foot)

        rx, ry = _make_foot_coords(right_cx, foot_w, foot_h, mirror=False)
        self._right_foot = pg.PlotDataItem(rx, ry,
            pen=pg.mkPen(color=(180, 180, 200, 100), width=2))
        self.addItem(self._right_foot)

        # Phase-colored CoP trail (drawn behind the LoP elements)
        self._trail = pg.ScatterPlotItem(size=4, pen=None)
        self.addItem(self._trail)

        # Current CoP dot
        self._cop_dot = pg.ScatterPlotItem(
            size=12, pen=pg.mkPen("w", width=2),
            brush=pg.mkBrush(0, 255, 100, 200))
        self.addItem(self._cop_dot)

        # Per-foot CoP dots
        self._left_dot = pg.ScatterPlotItem(
            size=16, pen=pg.mkPen("w", width=2),
            brush=pg.mkBrush(100, 170, 255, 220))
        self.addItem(self._left_dot)

        self._right_dot = pg.ScatterPlotItem(
            size=16, pen=pg.mkPen("w", width=2),
            brush=pg.mkBrush(255, 100, 100, 220))
        self.addItem(self._right_dot)

        # Line of pressure (dashed green)
        self._pressure_line = pg.PlotDataItem(
            pen=pg.mkPen(color=(80, 220, 120), width=3, style=Qt.DashLine))
        self.addItem(self._pressure_line)

        # Angle text
        self._angle_text = pg.TextItem("", color=(80, 220, 120), anchor=(0.5, 0.0))
        self._angle_text.setPos(0, hl + 35)
        font = self._angle_text.textItem.font()
        font.setPointSize(11)
        font.setBold(True)
        self._angle_text.setFont(font)
        self.addItem(self._angle_text, ignoreBounds=True)

        # L/R percentage text
        self._left_pct_text = pg.TextItem("", color=(100, 170, 255), anchor=(0.5, 1))
        self._left_pct_text.setPos(left_cx, -hl - 25)
        font_pct = self._left_pct_text.textItem.font()
        font_pct.setPointSize(11)
        font_pct.setBold(True)
        self._left_pct_text.setFont(font_pct)
        self.addItem(self._left_pct_text, ignoreBounds=True)

        self._right_pct_text = pg.TextItem("", color=(255, 100, 100), anchor=(0.5, 1))
        self._right_pct_text.setPos(right_cx, -hl - 25)
        self._right_pct_text.setFont(font_pct)
        self.addItem(self._right_pct_text, ignoreBounds=True)

        # Store foot center x positions for CoP dot placement
        self._left_cx = left_cx
        self._right_cx = right_cx

        # Trail buffers
        self._trail_xs: list[float] = []
        self._trail_ys: list[float] = []
        self._trail_ts: list[float] = []
        self._trail_phases: list[SwingPhase] = []

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()
        self.getViewBox().sigRangeChanged.connect(self._position_readouts)
        self._position_readouts()

    def _position_readouts(self, *_args) -> None:
        (xmin, xmax), (ymin, ymax) = self.getViewBox().viewRange()
        width, height = xmax - xmin, ymax - ymin
        self._angle_text.setPos(xmin + width / 2, ymax - height * 0.03)
        self._left_pct_text.setPos(xmin + width * 0.25, ymin + height * 0.03)
        self._right_pct_text.setPos(xmin + width * 0.75, ymin + height * 0.03)

    def update(self, sample: CoPSample, phase: SwingPhase = SwingPhase.IDLE) -> None:
        # --- Buffer CoP trail data (always, even if not visible) ---
        self._trail_xs.append(sample.cop_x)
        self._trail_ys.append(sample.cop_y)
        self._trail_ts.append(sample.timestamp)
        self._trail_phases.append(phase)

        cutoff = sample.timestamp - self.TRAIL_SECONDS
        while self._trail_ts and self._trail_ts[0] < cutoff:
            self._trail_xs.pop(0)
            self._trail_ys.pop(0)
            self._trail_ts.pop(0)
            self._trail_phases.pop(0)

        while len(self._trail_ts) > self.TRAIL_MAX_POINTS:
            self._trail_xs.pop(0)
            self._trail_ys.pop(0)
            self._trail_ts.pop(0)
            self._trail_phases.pop(0)

        if not self.isVisible():
            return

        # --- Line of Pressure ---
        tl = sample.raw.top_left
        bl = sample.raw.bottom_left
        tr = sample.raw.top_right
        br = sample.raw.bottom_right

        hl = BOARD_LENGTH / 2
        left_total = tl + bl
        right_total = tr + br

        left_cop_y = hl * (tl - bl) / left_total if left_total > 1 else 0.0
        right_cop_y = hl * (tr - br) / right_total if right_total > 1 else 0.0

        self._left_dot.setData([self._left_cx], [left_cop_y])
        self._right_dot.setData([self._right_cx], [right_cop_y])

        self._pressure_line.setData(
            [self._left_cx, self._right_cx],
            [left_cop_y, right_cop_y])

        dx = self._right_cx - self._left_cx
        dy = right_cop_y - left_cop_y
        angle_deg = math.degrees(math.atan2(dy, dx))
        self._angle_text.setText(f"LoP: {angle_deg:.1f}\u00b0")

        self._left_pct_text.setText(f"{sample.pct_left:.0f}%")
        self._right_pct_text.setText(f"{sample.pct_right:.0f}%")

        # --- Phase-colored CoP trail ---
        n = len(self._trail_xs)
        if n > 0:
            alphas = np.linspace(30, 180, n, dtype=int)
            brushes = []
            for i, p in enumerate(self._trail_phases):
                r, g, b = _PHASE_COLORS.get(p, (128, 128, 128))
                brushes.append(pg.mkBrush(r, g, b, int(alphas[i])))
            self._trail.setData(self._trail_xs, self._trail_ys, brush=brushes)

            # Current CoP dot
            self._cop_dot.setData([self._trail_xs[-1]], [self._trail_ys[-1]])

    def clear_data(self) -> None:
        self._left_dot.clear()
        self._right_dot.clear()
        self._pressure_line.clear()
        self._angle_text.setText("")
        self._left_pct_text.setText("")
        self._right_pct_text.setText("")
        self._trail_xs.clear()
        self._trail_ys.clear()
        self._trail_ts.clear()
        self._trail_phases.clear()
        self._trail.clear()
        self._cop_dot.clear()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setBackground(t["surface"])
        self.setTitle("Pressure Map", color=t["plot_fg"])
        self._angle_text.setColor(theme.readable_color("#50dc78", t["surface"]))
        self._left_pct_text.setColor(theme.readable_color("#64aaff", t["surface"]))
        self._right_pct_text.setColor(theme.readable_color("#ff6464", t["surface"]))
