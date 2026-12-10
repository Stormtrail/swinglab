"""Horizontal bar of configurable key metrics displayed between toolbar and dashboard."""

import time

from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QFrame, QMenu, QScrollArea, QSizePolicy
from PySide6.QtGui import QAction, QFont, QFontMetrics
from PySide6.QtCore import Qt

from .metric_registry import METRIC_REGISTRY, MetricDef
from .tile_config import load_tile_config, save_tile_config
from . import theme


class MetricCell(QWidget):
    """Single metric: big value on top, small label below."""

    def __init__(self, label: str, width: int = 110, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(0)

        self._value_label = QLabel("--")
        self._value_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._value_label)

        self._name_label = QLabel(label)
        self._name_label.setAlignment(Qt.AlignCenter)
        self._name_label.setWordWrap(True)
        layout.addWidget(self._name_label)

        self.setFixedWidth(width)
        self.apply_theme()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self._value_label.setStyleSheet(
            f"font-size: 24px; font-weight: bold; color: {t['text']};"
        )
        self._name_label.setStyleSheet(f"font-size: 11px; color: {t['text_secondary']};")

    def set_value(self, text: str, color: str = "white") -> None:
        self._value_label.setText(text)
        self._value_label.setToolTip(text)
        color = theme.readable_color(color, theme.current_theme()["panel_bg"])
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
    sep.setStyleSheet(f"color: {theme.current_theme()['border']};")
    sep.setFixedWidth(1)
    return sep


class KeyMetricsBar(QWidget):
    """Horizontal bar of key metrics in large text, driven by metric registry."""

    def __init__(self, tile_keys: list[str] | None = None, parent=None):
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer.addWidget(self._scroll)
        self._content = QWidget()
        self._scroll.setWidget(self._content)
        self._layout = QHBoxLayout(self._content)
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

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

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
                separator = _make_separator()
                self._layout.addWidget(separator)
                separator.show()
            cell = MetricCell(md.label, width=md.width)
            self._layout.addWidget(cell)
            cell.show()
            self._cells.append((key, cell))
            first = False

        self._layout.addStretch()
        self._update_scroll_height()

    def _update_scroll_height(self) -> None:
        self._content.ensurePolished()
        self._layout.activate()
        # Newly rebuilt cells may not have received a show event yet.
        # Measure their own hints, rather than an empty parent layout hint.
        margins = self._layout.contentsMargins()
        content_height = max((cell.sizeHint().height() for _, cell in self._cells), default=0)
        content_height += margins.top() + margins.bottom()
        height = content_height + self._scroll.horizontalScrollBar().sizeHint().height()
        self._scroll.setFixedHeight(height)
        self.setFixedHeight(height)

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
            cell.set_value("--", theme.current_theme()["text"])
        self._last_phase = ""

    # ---- Right-click context menu ----

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"KeyMetricsBar {{"
            f"  background: {t['panel_bg']};"
            f"  border: 1px solid {t['border']};"
            f"  border-radius: 6px;"
            f"}}"
        )
        self._content.setStyleSheet(f"background: {t['panel_bg']};")
        self._scroll.setStyleSheet(f"QScrollArea {{ background: {t['panel_bg']}; border: none; }}")
        # Update cells and separators
        for _key, cell in self._cells:
            cell.apply_theme()
        for i in range(self._layout.count()):
            w = self._layout.itemAt(i).widget()
            if isinstance(w, QFrame) and w.frameShape() == QFrame.VLine:
                w.setStyleSheet(f"color: {t['border']};")
        self._update_scroll_height()

    def contextMenuEvent(self, event) -> None:
        t = theme.current_theme()
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {t['panel_bg']}; color: {t['text']}; border: 1px solid {t['border']}; }}"
            f"QMenu::item:selected {{ background: {t['button_bg']}; }}"
        )
        action = QAction("Configure Tiles\u2026", self)
        action.triggered.connect(self._open_configure_dialog)
        menu.addAction(action)
        menu.exec(event.globalPos())

    def _open_configure_dialog(self) -> None:
        from .configure_tiles_dialog import ConfigureTilesDialog
        from .settings_config import load_settings, save_settings

        settings = load_settings()
        current_overlay = list(settings.get("overlay_pose_metrics", []))

        dlg = ConfigureTilesDialog(
            self._tile_keys,
            current_overlay_keys=current_overlay,
            parent=self,
        )
        if dlg.exec() == ConfigureTilesDialog.Accepted:
            # Save tile keys (existing behavior)
            new_tile_keys = dlg.selected_keys()
            self.rebuild(new_tile_keys)
            save_tile_config(new_tile_keys)

            # Save overlay keys to AppSettings
            new_overlay_keys = dlg.selected_overlay_keys()
            fresh = load_settings()
            fresh["overlay_pose_metrics"] = new_overlay_keys
            save_settings(fresh)

            # Live-refresh any camera tabs that have refresh_overlay_config()
            from PySide6.QtWidgets import QApplication
            for widget in QApplication.allWidgets():
                if hasattr(widget, "refresh_overlay_config"):
                    try:
                        widget.refresh_overlay_config()
                    except Exception:
                        pass  # Don't let one broken widget stop the others
