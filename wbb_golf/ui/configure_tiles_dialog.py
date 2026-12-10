"""Dual-list dialog for choosing and ordering display metrics.

Two tabs:
- Key Metrics Bar: the configurable horizontal bar above the dashboard
- Video Overlay: the text block in the top-left of each camera view
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QDialogButtonBox, QTabWidget, QWidget,
)
from PySide6.QtCore import Qt

from .metric_registry import METRIC_REGISTRY, ALL_CATEGORIES
from .tile_config import DEFAULT_TILES
from . import theme
from .responsive_layout import fit_dialog


# Default overlay keys if the dialog is opened without an existing list.
# Must match AppSettings.overlay_pose_metrics default.
_DEFAULT_OVERLAY_KEYS = [
    "hip_rotation",
    "shoulder_rotation",
    "x_factor",
    "torso_forward_bend",
]


class _DualListPane(QWidget):
    """Reusable Available/Active dual-list with add/remove/up/down controls.

    Used twice inside ConfigureTilesDialog — once for tiles (all categories)
    and once for the video overlay (Camera/Pose only).
    """

    def __init__(self, current_keys: list[str], category_filter: str | None = None,
                 available_label: str = "Available:",
                 active_label: str = "Active:",
                 parent=None):
        super().__init__(parent)
        self._keys: list[str] = list(current_keys)
        self._category_filter = category_filter

        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)

        # Available list (left)
        left_col = QVBoxLayout()
        left_col.addWidget(QLabel(available_label))
        self._available_list = QListWidget()
        left_col.addWidget(self._available_list)
        body.addLayout(left_col, stretch=1)

        # Transfer buttons (center)
        btn_col = QVBoxLayout()
        btn_col.addStretch()
        self._add_btn = QPushButton("\u25b6")  # ▶
        self._add_btn.setToolTip("Add selected")
        self._add_btn.clicked.connect(self._on_add)
        btn_col.addWidget(self._add_btn)

        self._remove_btn = QPushButton("\u25c0")  # ◀
        self._remove_btn.setToolTip("Remove selected")
        self._remove_btn.clicked.connect(self._on_remove)
        btn_col.addWidget(self._remove_btn)

        btn_col.addSpacing(16)

        self._up_btn = QPushButton("\u25b2")  # ▲
        self._up_btn.setToolTip("Move up")
        self._up_btn.clicked.connect(self._on_move_up)
        btn_col.addWidget(self._up_btn)

        self._down_btn = QPushButton("\u25bc")  # ▼
        self._down_btn.setToolTip("Move down")
        self._down_btn.clicked.connect(self._on_move_down)
        btn_col.addWidget(self._down_btn)
        btn_col.addStretch()
        body.addLayout(btn_col)

        # Active list (right)
        right_col = QVBoxLayout()
        right_col.addWidget(QLabel(active_label))
        self._active_list = QListWidget()
        right_col.addWidget(self._active_list)
        body.addLayout(right_col, stretch=1)

        self._populate()

    def _iter_filtered_categories(self):
        """Yield (category, list[MetricDef]) respecting the filter."""
        categories = (
            [self._category_filter]
            if self._category_filter is not None
            else ALL_CATEGORIES
        )
        for category in categories:
            cat_metrics = [
                md for md in METRIC_REGISTRY.values()
                if md.category == category
            ]
            yield category, cat_metrics

    def _populate(self) -> None:
        self._active_list.clear()
        self._available_list.clear()

        active_set = set(self._keys)
        for key in self._keys:
            if key in METRIC_REGISTRY:
                md = METRIC_REGISTRY[key]
                item = QListWidgetItem(md.label)
                item.setData(Qt.UserRole, key)
                self._active_list.addItem(item)

        for category, cat_metrics in self._iter_filtered_categories():
            available = [md for md in cat_metrics if md.key not in active_set]
            if not available:
                continue
            # Header (only if multiple categories are visible)
            if self._category_filter is None:
                header = QListWidgetItem(f"-- {category} --")
                header.setFlags(Qt.NoItemFlags)
                header.setForeground(Qt.gray)
                self._available_list.addItem(header)
                indent = "  "
            else:
                indent = ""
            for md in available:
                item = QListWidgetItem(f"{indent}{md.label}")
                item.setData(Qt.UserRole, md.key)
                self._available_list.addItem(item)

    def _on_add(self) -> None:
        item = self._available_list.currentItem()
        if item is None:
            return
        key = item.data(Qt.UserRole)
        if key is None:
            return  # category header
        self._keys.append(key)
        self._populate()

    def _on_remove(self) -> None:
        item = self._active_list.currentItem()
        if item is None:
            return
        key = item.data(Qt.UserRole)
        if key in self._keys:
            self._keys.remove(key)
        self._populate()

    def _on_move_up(self) -> None:
        row = self._active_list.currentRow()
        if row <= 0:
            return
        self._keys[row - 1], self._keys[row] = self._keys[row], self._keys[row - 1]
        self._populate()
        self._active_list.setCurrentRow(row - 1)

    def _on_move_down(self) -> None:
        row = self._active_list.currentRow()
        if row < 0 or row >= len(self._keys) - 1:
            return
        self._keys[row], self._keys[row + 1] = self._keys[row + 1], self._keys[row]
        self._populate()
        self._active_list.setCurrentRow(row + 1)

    def selected_keys(self) -> list[str]:
        return list(self._keys)

    def reset_to(self, default_keys: list[str]) -> None:
        self._keys = list(default_keys)
        self._populate()


class ConfigureTilesDialog(QDialog):
    """Dialog to configure Key Metrics Bar tiles and Video Overlay metrics.

    The class name is preserved for backward compatibility with existing
    callers. The window title is 'Configure Display' to reflect expanded
    scope.
    """

    def __init__(self, current_tile_keys: list[str],
                 current_overlay_keys: list[str] | None = None,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure Display")
        self.setMinimumSize(520, 320)

        if current_overlay_keys is None:
            current_overlay_keys = list(_DEFAULT_OVERLAY_KEYS)

        outer = QVBoxLayout(self)

        # Tab widget with two panes
        self._tabs = QTabWidget()
        self._tile_pane = _DualListPane(
            current_tile_keys,
            category_filter=None,  # all categories
            available_label="Available metrics:",
            active_label="Active tiles:",
        )
        self._overlay_pane = _DualListPane(
            current_overlay_keys,
            category_filter="Camera/Pose",  # overlay only shows pose metrics
            available_label="Available pose metrics:",
            active_label="Shown on video:",
        )
        self._tabs.addTab(self._tile_pane, "Key Metrics Bar")
        self._tabs.addTab(self._overlay_pane, "Video Overlay")
        outer.addWidget(self._tabs)

        # Bottom row: Reset | OK | Cancel
        bottom = QHBoxLayout()
        reset_btn = QPushButton("Reset Defaults")
        reset_btn.setToolTip("Reset the currently-visible tab to defaults")
        reset_btn.clicked.connect(self._on_reset)
        bottom.addWidget(reset_btn)
        bottom.addStretch()

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.setStyleSheet("QPushButton { min-width: 70px; }")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        bottom.addWidget(button_box)
        outer.addLayout(bottom)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()
        fit_dialog(self, 640, 520)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; font-weight: bold; }}"
            f"QListWidget {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"}}"
            f"QListWidget::item {{ padding: 4px; }}"
            f"QListWidget::item:selected {{ background: {t['button_bg']}; }}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 6px 12px; border-radius: 4px; min-width: 32px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QTabWidget::pane {{ border: 1px solid {t['border']}; }}"
            f"QTabBar::tab {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  padding: 6px 14px; border: 1px solid {t['border']};"
            f"}}"
            f"QTabBar::tab:selected {{ background: {t['button_bg']}; }}"
        )

    def _on_reset(self) -> None:
        """Reset only the currently-visible tab."""
        if self._tabs.currentWidget() is self._tile_pane:
            self._tile_pane.reset_to(DEFAULT_TILES)
        else:
            self._overlay_pane.reset_to(_DEFAULT_OVERLAY_KEYS)

    # ---- Result accessors ----

    def selected_keys(self) -> list[str]:
        """Return the user's chosen tile keys (preserved for backward compat)."""
        return self._tile_pane.selected_keys()

    def selected_overlay_keys(self) -> list[str]:
        """Return the user's chosen video overlay metric keys."""
        return self._overlay_pane.selected_keys()
