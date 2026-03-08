"""Line of Pressure visualization — connects per-foot CoP with an angled line."""

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from ..board.base import BOARD_WIDTH, BOARD_LENGTH
from ..processing.cop import CoPSample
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
    """Displays per-foot CoP with a 'line of pressure' connecting them.

    Mimics professional pressure plates: two foot outlines with CoP dots
    and a dashed line between them. The angle of the line from horizontal
    indicates front/back pressure asymmetry between feet.
    """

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
        self._angle_text = pg.TextItem("", color=(80, 220, 120), anchor=(0.5, 1.0))
        self._angle_text.setPos(0, hl + 35)
        font = self._angle_text.textItem.font()
        font.setPointSize(14)
        font.setBold(True)
        self._angle_text.setFont(font)
        self.addItem(self._angle_text)

        # L/R percentage text
        self._left_pct_text = pg.TextItem("", color=(100, 170, 255), anchor=(0.5, 0))
        self._left_pct_text.setPos(left_cx, -hl - 25)
        font_pct = self._left_pct_text.textItem.font()
        font_pct.setPointSize(13)
        font_pct.setBold(True)
        self._left_pct_text.setFont(font_pct)
        self.addItem(self._left_pct_text)

        self._right_pct_text = pg.TextItem("", color=(255, 100, 100), anchor=(0.5, 0))
        self._right_pct_text.setPos(right_cx, -hl - 25)
        self._right_pct_text.setFont(font_pct)
        self.addItem(self._right_pct_text)

        # Store foot center x positions for CoP dot placement
        self._left_cx = left_cx
        self._right_cx = right_cx

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def update(self, sample: CoPSample) -> None:
        if not self.isVisible():
            return

        tl = sample.raw.top_left
        bl = sample.raw.bottom_left
        tr = sample.raw.top_right
        br = sample.raw.bottom_right

        hl = BOARD_LENGTH / 2
        left_total = tl + bl
        right_total = tr + br

        # Per-foot CoP_y (front-back position within each foot)
        left_cop_y = hl * (tl - bl) / left_total if left_total > 1 else 0.0
        right_cop_y = hl * (tr - br) / right_total if right_total > 1 else 0.0

        # Place dots at the foot center x, per-foot CoP y
        self._left_dot.setData([self._left_cx], [left_cop_y])
        self._right_dot.setData([self._right_cx], [right_cop_y])

        # Draw the line of pressure between the two CoP points
        self._pressure_line.setData(
            [self._left_cx, self._right_cx],
            [left_cop_y, right_cop_y])

        # Compute angle from horizontal
        dx = self._right_cx - self._left_cx
        dy = right_cop_y - left_cop_y
        angle_deg = math.degrees(math.atan2(dy, dx))
        self._angle_text.setText(f"Line of Pressure: {angle_deg:.1f}\u00b0")

        # L/R weight percentages
        self._left_pct_text.setText(f"{sample.pct_left:.0f}%")
        self._right_pct_text.setText(f"{sample.pct_right:.0f}%")

    def clear_data(self) -> None:
        self._left_dot.clear()
        self._right_dot.clear()
        self._pressure_line.clear()
        self._angle_text.setText("")
        self._left_pct_text.setText("")
        self._right_pct_text.setText("")

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setBackground(t["surface"])
        self.setTitle("Line of Pressure", color=t["plot_fg"])
