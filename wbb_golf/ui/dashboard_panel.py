"""Bordered tile container with optional mini-tab switching for the dashboard."""

from PyQt5.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QStackedWidget, QWidget, QSizePolicy,
)
from PyQt5.QtCore import Qt, pyqtSignal


class DashboardPanel(QFrame):
    """Bordered tile container with optional mini-tab switching."""

    tab_add_requested = pyqtSignal()

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet(
            "DashboardPanel {"
            "  background: #252540;"
            "  border: 1px solid #3a3a5c;"
            "  border-radius: 6px;"
            "}"
        )
        self.setMinimumSize(200, 150)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(2)

        # Header row: title + optional mini-tab buttons
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        self._title_label = QLabel(title)
        self._title_label.setStyleSheet(
            "font-size: 11px; color: #888; border: none; background: transparent;"
        )
        header.addWidget(self._title_label)
        header.addStretch()

        self._tab_button_layout = QHBoxLayout()
        self._tab_button_layout.setSpacing(2)
        header.addLayout(self._tab_button_layout)

        self._layout.addLayout(header)

        # Body: single widget or stacked widget for tabs
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("border: none; background: transparent;")
        self._layout.addWidget(self._stack, stretch=1)

        self._tab_buttons: list[QPushButton] = []

    def set_widget(self, widget: QWidget) -> None:
        """Set a single content widget (no tabs)."""
        self._stack.addWidget(widget)

    def add_tab(self, widget: QWidget, label: str) -> None:
        """Add a tabbed widget with a mini-tab button."""
        index = self._stack.count()
        self._stack.addWidget(widget)

        btn = QPushButton(label)
        btn.setStyleSheet(
            "QPushButton {"
            "  padding: 3px 8px; font-size: 10px; border: none;"
            "  background: transparent; color: #888; border-radius: 3px;"
            "}"
            "QPushButton:hover { background: #3a3a5c; color: white; }"
        )
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda checked, i=index: self._on_tab_clicked(i))
        self._tab_button_layout.addWidget(btn)
        self._tab_buttons.append(btn)

        # Highlight the first tab by default
        if index == 0:
            self._highlight_tab(0)

    def _on_tab_clicked(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._highlight_tab(index)

    def enable_add_button(self) -> None:
        """Add a '+' button to the tab button row that emits tab_add_requested."""
        btn = QPushButton("+")
        btn.setStyleSheet(
            "QPushButton {"
            "  padding: 3px 8px; font-size: 10px; border: none;"
            "  background: transparent; color: #888; border-radius: 3px;"
            "}"
            "QPushButton:hover { background: #3a3a5c; color: white; }"
        )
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
        for i, btn in enumerate(self._tab_buttons):
            if i == active_index:
                btn.setStyleSheet(
                    "QPushButton {"
                    "  padding: 3px 8px; font-size: 10px; border: none;"
                    "  background: #4a4a6c; color: white; border-radius: 3px;"
                    "}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton {"
                    "  padding: 3px 8px; font-size: 10px; border: none;"
                    "  background: transparent; color: #888; border-radius: 3px;"
                    "}"
                    "QPushButton:hover { background: #3a3a5c; color: white; }"
                )
