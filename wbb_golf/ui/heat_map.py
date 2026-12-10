"""2D interpolated pressure heat map visualization."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from ..board.base import BOARD_WIDTH, BOARD_LENGTH
from ..processing.cop import CoPSample
from . import theme


class HeatMapWidget(pg.PlotWidget):
    """Displays a 2D bilinear-interpolated pressure map from 4 corner sensors.

    Pre-computes interpolation weights on a fixed grid for efficiency.
    Uses the inferno colormap and overlays board outline + CoP dot.
    """

    GRID_W = 50   # columns (left-right)
    GRID_H = 28   # rows (back-front)

    def __init__(self, parent=None, *, mode="distribution"):
        super().__init__(parent)
        if mode not in ("distribution", "loading"):
            raise ValueError("Unknown heat-map mode")
        self.mode = mode
        self.setLabel("bottom", "Left-Right", units="mm")
        self.setLabel("left", "Back-Front", units="mm")
        self.getAxis("bottom").enableAutoSIPrefix(False)
        self.getAxis("left").enableAutoSIPrefix(False)
        self.setAspectLocked(True)

        hw = BOARD_WIDTH / 2
        hl = BOARD_LENGTH / 2
        margin = 30
        self.setXRange(-hw - margin, hw + margin)
        self.setYRange(-hl - margin, hl + margin)

        # Pre-compute bilinear interpolation weights
        # Normalized coords: u in [0,1] left-to-right, v in [0,1] bottom-to-top
        u = np.linspace(0, 1, self.GRID_W)
        v = np.linspace(0, 1, self.GRID_H)
        uu, vv = np.meshgrid(u, v)  # shape (GRID_H, GRID_W)

        # Weights for each corner: P(u,v) = BL*(1-u)*(1-v) + BR*u*(1-v) + TL*(1-u)*v + TR*u*v
        self._w_bl = (1 - uu) * (1 - vv)
        self._w_br = uu * (1 - vv)
        self._w_tl = (1 - uu) * vv
        self._w_tr = uu * vv

        # Image item for the heat map
        self._image = pg.ImageItem()
        # Position the image to align with board coordinates
        self.addItem(self._image)

        # Colormap — build a warm "inferno-like" LUT
        self._lut = self._make_inferno_lut()
        self._image.setLookupTable(self._lut)
        self._image.setLevels([0, 1])
        self.setToolTip("Interpolated grouped corner loads, not a measured footprint. Colors use a fixed scale.")

        # Board outline
        self._board_rect = pg.PlotDataItem(
            [-hw, hw, hw, -hw, -hw],
            [-hl, -hl, hl, hl, -hl],
            pen=pg.mkPen("w", width=2),
        )
        self.addItem(self._board_rect)

        # Corner labels
        for label, x, y, anchor in [
            ("TL", -hw + 12, hl - 12, (0, 0)),
            ("TR", hw - 12, hl - 12, (1, 0)),
            ("BL", -hw + 12, -hl + 12, (0, 1)),
            ("BR", hw - 12, -hl + 12, (1, 1)),
        ]:
            text = pg.TextItem(label, color="w", anchor=anchor,
                               fill=pg.mkBrush(0, 0, 0, 160))
            text.setPos(x, y)
            self.addItem(text, ignoreBounds=True)

        # CoP dot overlay
        self._dot = pg.ScatterPlotItem(
            size=12, pen=pg.mkPen("w", width=2), brush=pg.mkBrush(0, 255, 100, 200)
        )
        self.addItem(self._dot)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    @staticmethod
    def _make_inferno_lut() -> np.ndarray:
        """Generate a 256-entry inferno-like colormap LUT."""
        lut = np.zeros((256, 4), dtype=np.ubyte)
        for i in range(256):
            t = i / 255.0
            # Simplified inferno: black -> purple -> orange -> yellow
            r = int(255 * min(1, max(0, 1.5 * t - 0.1)))
            g = int(255 * min(1, max(0, 1.5 * t - 0.5)))
            b = int(255 * min(1, max(0, 0.5 + 2.0 * (0.3 - abs(t - 0.3)))))
            lut[i] = [r, g, b, 255]
        return lut

    def update(self, sample: CoPSample) -> None:
        if not self.isVisible():
            return

        tl = sample.raw.top_left
        tr = sample.raw.top_right
        bl = sample.raw.bottom_left
        br = sample.raw.bottom_right

        # Bilinear interpolation
        grid = self._w_bl * bl + self._w_br * br + self._w_tl * tl + self._w_tr * tr

        # Fixed scale: distribution is a share of total load, not frame-min/max.
        # Loading is displayed against a fixed 50 kg-equivalent corner scale.
        denominator = sample.total_kg if self.mode == "distribution" else 50.0
        grid = np.clip(grid / denominator, 0, 1) if denominator > 0 else np.zeros_like(grid)

        self._image.setImage(grid.T, autoLevels=False)
        # ImageItem needs an actual pixel array before mapping to millimetres.
        self._image.setRect(-BOARD_WIDTH / 2, -BOARD_LENGTH / 2, BOARD_WIDTH, BOARD_LENGTH)

        # Update CoP dot
        self._dot.setData([sample.cop_x], [sample.cop_y])

    def clear_data(self) -> None:
        self._image.clear()
        self._dot.clear()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setBackground(t["plot_bg"])
        for axis_name in ("bottom", "left"):
            axis = self.getAxis(axis_name)
            axis.setTextPen(t["plot_fg"])
            axis.setPen(t["text_secondary"])
        self.setTitle("Interpolated load: 0–100% of total" if self.mode == "distribution" else "Interpolated load: 0–50 kg per region", color=t["plot_fg"])
        self._board_rect.setPen(pg.mkPen(t["plot_fg"], width=2))
        self._dot.setPen(pg.mkPen(t["plot_fg"], width=2))
