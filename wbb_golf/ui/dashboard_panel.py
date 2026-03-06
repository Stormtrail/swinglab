"""Bordered tile container with optional mini-tab switching for the dashboard."""

from PyQt5.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QStackedWidget, QWidget, QSizePolicy,
)
from PyQt5.QtCore import Qt, pyqtSignal

from . import theme


class DashboardPanel(QFrame):
    """Bordered tile container with optional mini-tab switching."""

    tab_add_requested = pyqtSignal()

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumSize(200, 150)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(2)

        # Header row: title + optional mini-tab buttons
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        self._title_label = QLabel(title)
        header.addWidget(self._title_label)
        header.addStretch()

        self._tab_button_layout = QHBoxLayout()
        self._tab_button_layout.setSpacing(2)
        header.addLayout(self._tab_button_layout)

        self._layout.addLayout(header)

        # Body: single widget or stacked widget for tabs
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("QStackedWidget { border: none; background: transparent; }")
        self._layout.addWidget(self._stack, stretch=1)

        self._tab_buttons: list[QPushButton] = []

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def set_widget(self, widget: QWidget) -> None:
        """Set a single content widget (no tabs)."""
        self._stack.addWidget(widget)

    def add_tab(self, widget: QWidget, label: str) -> None:
        """Add a tabbed widget with a mini-tab button."""
        index = self._stack.count()
        self._stack.addWidget(widget)

        btn = QPushButton(label)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda checked, i=index: self._on_tab_clicked(i))
        self._tab_button_layout.addWidget(btn)
        self._tab_buttons.append(btn)

        # Style all tab buttons (active + inactive)
        self._highlight_tab(self._stack.currentIndex())

    def _on_tab_clicked(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._highlight_tab(index)

    def enable_add_button(self) -> None:
        """Add a '+' button to the tab button row that emits tab_add_requested."""
        btn = QPushButton("+")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("Add camera")
        btn.clicked.connect(self.tab_add_requested)
        self._tab_button_layout.addWidget(btn)
        self._add_button = btn

    def remove_tab(self, widget: QWidget) -> None:
        """Remove a widget and its corresponding tab button from the panel."""
        index = self._stack.indexOf(widget)
        if index < 0:
            return

        self._stack.removeWidget(widget)

        if index < len(self._tab_buttons):
            btn = self._tab_buttons.pop(index)
            self._tab_button_layout.removeWidget(btn)
            btn.deleteLater()

        # Re-bind remaining tab button click handlers
        for i, btn in enumerate(self._tab_buttons):
            try:
                btn.clicked.disconnect()
            except TypeError:
                pass
            btn.clicked.connect(lambda checked, idx=i: self._on_tab_clicked(idx))

        # Show last tab if available
        if self._stack.count() > 0:
            new_index = min(index, self._stack.count() - 1)
            self._stack.setCurrentIndex(new_index)
            self._highlight_tab(new_index)

    def set_body_widget(self, widget: QWidget) -> None:
        """Replace tabs with a single body widget (e.g. DualCameraView)."""
        self._stack.hide()
        # Hide tab buttons
        for btn in self._tab_buttons:
            btn.hide()
        if hasattr(self, "_add_button"):
            self._add_button.hide()
        self._title_label.hide()
        self._body_widget = widget
        self._layout.addWidget(widget, stretch=1)

    def restore_tabs(self) -> None:
        """Remove the body widget and restore the original tab stack."""
        if hasattr(self, "_body_widget") and self._body_widget is not None:
            self._layout.removeWidget(self._body_widget)
            self._body_widget.setParent(None)
            self._body_widget = None
        self._stack.show()
        for btn in self._tab_buttons:
            btn.show()
        if hasattr(self, "_add_button"):
            self._add_button.show()
        self._title_label.show()

    def _highlight_tab(self, active_index: int) -> None:
        t = theme.current_theme()
        for i, btn in enumerate(self._tab_buttons):
            if i == active_index:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  padding: 3px 8px; font-size: 10px; border: none;"
                    f"  background: {t['button_active']}; color: {t['text']}; border-radius: 3px;"
                    f"}}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  padding: 3px 8px; font-size: 10px; border: none;"
                    f"  background: transparent; color: {t['text_muted']}; border-radius: 3px;"
                    f"}}"
                    f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
                )

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"DashboardPanel {{"
            f"  background: {t['panel_bg']};"
            f"  border: 1px solid {t['border']};"
            f"  border-radius: 6px;"
            f"}}"
        )
        self._title_label.setStyleSheet(
            f"font-size: 11px; color: {t['text_muted']}; border: none; background: transparent;"
        )
        self._stack.setStyleSheet("QStackedWidget { border: none; background: transparent; }")
        # Re-apply add button style if present
        if hasattr(self, "_add_button"):
            self._add_button.setStyleSheet(
                f"QPushButton {{"
                f"  padding: 3px 8px; font-size: 10px; border: none;"
                f"  background: transparent; color: {t['text_muted']}; border-radius: 3px;"
                f"}}"
                f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
            )
        # Re-highlight active tab
        active = self._stack.currentIndex()
        if self._tab_buttons:
            self._highlight_tab(active)
