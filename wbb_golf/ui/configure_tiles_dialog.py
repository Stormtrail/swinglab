"""Dual-list dialog for choosing and ordering key metric tiles."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QDialogButtonBox,
)
from PySide6.QtCore import Qt

from .metric_registry import METRIC_REGISTRY, ALL_CATEGORIES
from .tile_config import DEFAULT_TILES
from . import theme


class ConfigureTilesDialog(QDialog):
    """Dialog to add/remove/reorder key metric tiles."""

    def __init__(self, current_keys: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure Tiles")
        self.setMinimumSize(520, 400)

        self._result_keys: list[str] = list(current_keys)

        outer = QVBoxLayout(self)

        body = QHBoxLayout()
        outer.addLayout(body)

        # --- Available list (left) ---
        left_col = QVBoxLayout()
        left_col.addWidget(QLabel("Available:"))
        self._available_list = QListWidget()
        left_col.addWidget(self._available_list)
        body.addLayout(left_col, stretch=1)

        # --- Transfer buttons (center) ---
        btn_col = QVBoxLayout()
        btn_col.addStretch()
        self._add_btn = QPushButton("\u25b6")  # ▶
        self._add_btn.setToolTip("Add selected tile")
        self._add_btn.clicked.connect(self._on_add)
        btn_col.addWidget(self._add_btn)

        self._remove_btn = QPushButton("\u25c0")  # ◀
        self._remove_btn.setToolTip("Remove selected tile")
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

        # --- Active list (right) ---
        right_col = QVBoxLayout()
        right_col.addWidget(QLabel("Active Tiles:"))
        self._active_list = QListWidget()
        right_col.addWidget(self._active_list)
        body.addLayout(right_col, stretch=1)

        # --- Bottom buttons ---
        bottom = QHBoxLayout()
        reset_btn = QPushButton("Reset Defaults")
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

        self._populate()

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
        )

    # ---- Population ----

    def _populate(self) -> None:
        self._active_list.clear()
        self._available_list.clear()

        active_set = set(self._result_keys)
        for key in self._result_keys:
            if key in METRIC_REGISTRY:
                md = METRIC_REGISTRY[key]
                item = QListWidgetItem(md.label)
                item.setData(Qt.UserRole, key)
                self._active_list.addItem(item)

        for category in ALL_CATEGORIES:
            cat_metrics = [
                md for md in METRIC_REGISTRY.values()
                if md.category == category and md.key not in active_set
            ]
            if not cat_metrics:
                continue
            header = QListWidgetItem(f"-- {category} --")
            header.setFlags(Qt.NoItemFlags)
            header.setForeground(Qt.gray)
            self._available_list.addItem(header)
            for md in cat_metrics:
                item = QListWidgetItem(f"  {md.label}")
                item.setData(Qt.UserRole, md.key)
                self._available_list.addItem(item)

    # ---- Actions ----

    def _on_add(self) -> None:
        item = self._available_list.currentItem()
        if item is None:
            return
        key = item.data(Qt.UserRole)
        if key is None:
            return  # category header
        self._result_keys.append(key)
        self._populate()

    def _on_remove(self) -> None:
        item = self._active_list.currentItem()
        if item is None:
            return
        key = item.data(Qt.UserRole)
        if key in self._result_keys:
            self._result_keys.remove(key)
        self._populate()

    def _on_move_up(self) -> None:
        row = self._active_list.currentRow()
        if row <= 0:
            return
        self._result_keys[row - 1], self._result_keys[row] = (
            self._result_keys[row], self._result_keys[row - 1]
        )
        self._populate()
        self._active_list.setCurrentRow(row - 1)

    def _on_move_down(self) -> None:
        row = self._active_list.currentRow()
        if row < 0 or row >= len(self._result_keys) - 1:
            return
        self._result_keys[row], self._result_keys[row + 1] = (
            self._result_keys[row + 1], self._result_keys[row]
        )
        self._populate()
        self._active_list.setCurrentRow(row + 1)

    def _on_reset(self) -> None:
        self._result_keys = list(DEFAULT_TILES)
        self._populate()

    # ---- Result ----

    def selected_keys(self) -> list[str]:
        """Return the user's chosen tile keys in order."""
        return list(self._result_keys)
