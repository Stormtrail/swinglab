"""Horizontal bar of configurable key metrics displayed between toolbar and dashboard."""

import time

from PyQt5.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QFrame, QMenu, QAction
from PyQt5.QtGui import QFont, QFontMetrics
from PyQt5.QtCore import Qt

from .metric_registry import METRIC_REGISTRY, MetricDef
from .tile_config import load_tile_config, save_tile_config


class MetricCell(QWidget):
    """Single metric: big value on top, small label below."""

    def __init__(self, label: str, width: int = 110, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(0)

        self._value_label = QLabel("--")
        self._value_label.setAlignment(Qt.AlignCenter)
        self._value_label.setStyleSheet(
            "font-size: 24px; font-weight: bold; color: white;"
        )
        layout.addWidget(self._value_label)

        self._name_label = QLabel(label)
        self._name_label.setAlignment(Qt.AlignCenter)
        self._name_label.setStyleSheet("font-size: 10px; color: #888;")
        layout.addWidget(self._name_label)

        self.setFixedWidth(width)

    def set_value(self, text: str, color: str = "white") -> None:
        self._value_label.setText(text)
        # Shrink font if text is too wide for the cell
        avail = self.width() - 12  # subtract margins
        size = 24
        if avail > 0:
            font = QFont()
            font.setPixelSize(size)
            font.setBold(True)
            while size > 14 and QFontMetrics(font).horizontalAdvance(text) > avail:
                size -= 1
                font.setPixelSize(size)
        self._value_label.setStyleSheet(
            f"font-size: {size}px; font-weight: bold; color: {color};"
        )


def _make_separator() -> QFrame:
    sep = QFrame()
    sep.setFrameShape(QFrame.VLine)
    sep.setStyleSheet("color: #3a3a5c;")
    sep.setFixedWidth(1)
    return sep


class KeyMetricsBar(QWidget):
    """Horizontal bar of key metrics in large text, driven by metric registry."""

    def __init__(self, tile_keys: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            "KeyMetricsBar {"
            "  background: #252540;"
            "  border: 1px solid #3a3a5c;"
            "  border-radius: 6px;"
            "}"
        )

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(0)

        # cells: list of (key, MetricCell) in display order
        self._cells: list[tuple[str, MetricCell]] = []
        self._tile_keys: list[str] = []

        # Throttle: numeric cells update at most every 150ms so they're readable
        self._REFRESH_INTERVAL = 0.15  # seconds
        self._last_refresh = 0.0
        self._last_phase = ""

        if tile_keys is None:
            tile_keys = load_tile_config()
        self.rebuild(tile_keys)

    def rebuild(self, tile_keys: list[str]) -> None:
        """Tear down and recreate cells from *tile_keys*."""
        # Clear existing widgets
        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        self._cells = []
        self._tile_keys = list(tile_keys)

        first = True
        for key in tile_keys:
            md = METRIC_REGISTRY.get(key)
            if md is None:
                continue
            if not first:
                self._layout.addWidget(_make_separator())
            cell = MetricCell(md.label, width=md.width)
            self._layout.addWidget(cell)
            self._cells.append((key, cell))
            first = False

        self._layout.addStretch()

    def update_values(self, values: dict[str, object]) -> None:
        """Single entry point: update all visible tiles from a flat values dict.

        Phase changes bypass the 150ms throttle to stay responsive.
        """
        # Always show phase changes immediately
        phase_val = values.get("phase")
        if phase_val is not None and str(phase_val) != self._last_phase:
            self._last_phase = str(phase_val)
            for key, cell in self._cells:
                if key == "phase":
                    md = METRIC_REGISTRY[key]
                    cell.set_value(md.format_fn(phase_val), md.color_fn(phase_val))

        # Throttle remaining numeric updates
        now = time.monotonic()
        if now - self._last_refresh < self._REFRESH_INTERVAL:
            return
        self._last_refresh = now

        for key, cell in self._cells:
            if key == "phase":
                # Phase already handled above; still update in case value
                # came in without a change (keeps display in sync)
                md = METRIC_REGISTRY[key]
                val = values.get(key)
                cell.set_value(md.format_fn(val), md.color_fn(val))
                continue
            val = values.get(key)
            md = METRIC_REGISTRY[key]
            cell.set_value(md.format_fn(val), md.color_fn(val))

    def clear(self) -> None:
        """Reset all cells to defaults."""
        for _key, cell in self._cells:
            cell.set_value("--", "white")
        self._last_phase = ""

    # ---- Right-click context menu ----

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #252540; color: white; border: 1px solid #3a3a5c; }"
            "QMenu::item:selected { background: #3a3a5c; }"
        )
        action = QAction("Configure Tiles\u2026", self)
        action.triggered.connect(self._open_configure_dialog)
        menu.addAction(action)
        menu.exec_(event.globalPos())

    def _open_configure_dialog(self) -> None:
        from .configure_tiles_dialog import ConfigureTilesDialog

        dlg = ConfigureTilesDialog(self._tile_keys, parent=self)
        if dlg.exec_() == ConfigureTilesDialog.Accepted:
            new_keys = dlg.selected_keys()
            self.rebuild(new_keys)
            save_tile_config(new_keys)
