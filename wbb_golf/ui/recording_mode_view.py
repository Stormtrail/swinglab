"""Recording mode view: cameras side-by-side + selectable data panel."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QPushButton,
    QStackedWidget, QLabel,
)
from PyQt5.QtCore import Qt, pyqtSignal

from .camera_tab import CameraTabWidget
from .overlay_sidebar import OverlaySidebar
from .transport_bar import TransportBar
from .recording_indicator import RecordingIndicator
from . import theme


class _DataSelectorPanel(QWidget):
    """Right-hand panel with selector buttons and a stacked widget."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self._button_row = QHBoxLayout()
        self._button_row.setContentsMargins(4, 4, 4, 2)
        self._button_row.setSpacing(2)
        layout.addLayout(self._button_row)

        self._stack = QStackedWidget()
        self._stack.setStyleSheet("border: none; background: transparent;")
        layout.addWidget(self._stack, stretch=1)

        self._buttons: list[QPushButton] = []
        self._widgets: list[QWidget] = []

    def add_widget(self, label: str, widget: QWidget) -> None:
        index = self._stack.count()
        self._stack.addWidget(widget)
        widget.show()
        self._widgets.append(widget)

        btn = QPushButton(label)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda checked, i=index: self._select(i))
        self._button_row.addWidget(btn)
        self._buttons.append(btn)

        if index == 0:
            self._highlight(0)

    def remove_widget(self, widget: QWidget) -> None:
        """Remove a widget from the stack (does not delete it)."""
        idx = self._stack.indexOf(widget)
        if idx < 0:
            return
        self._stack.removeWidget(widget)
        self._widgets.remove(widget)
        if idx < len(self._buttons):
            btn = self._buttons.pop(idx)
            self._button_row.removeWidget(btn)
            btn.deleteLater()
        # Re-bind button indices
        for i, btn in enumerate(self._buttons):
            try:
                btn.clicked.disconnect()
            except TypeError:
                pass
            btn.clicked.connect(lambda checked, idx=i: self._select(idx))
        if self._stack.count() > 0:
            new_idx = min(idx, self._stack.count() - 1)
            self._stack.setCurrentIndex(new_idx)
            self._highlight(new_idx)

    def _select(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._highlight(index)

    def _highlight(self, active: int) -> None:
        t = theme.current_theme()
        for i, btn in enumerate(self._buttons):
            if i == active:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  padding: 4px 8px; font-size: 10px; border: none;"
                    f"  background: {t['button_active']}; color: {t['text']}; border-radius: 3px;"
                    f"}}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  padding: 4px 8px; font-size: 10px; border: none;"
                    f"  background: transparent; color: {t['text_muted']}; border-radius: 3px;"
                    f"}}"
                    f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
                )


class RecordingModeView(QWidget):
    """Full-window recording mode: sidebar + cameras + data panel + transport."""

    exit_review_requested = pyqtSignal()
    start_recording_requested = pyqtSignal()
    stop_recording_requested = pyqtSignal()
    exit_setup_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._cameras: dict[str, CameraTabWidget] = {}
        self._is_recording = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Body row: sidebar + main splitter
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self._sidebar = OverlaySidebar()
        body.addWidget(self._sidebar)

        # Main splitter: cameras (65%) | data panel (35%)
        self._main_splitter = QSplitter(Qt.Horizontal)
        self._main_splitter.setHandleWidth(3)

        # Camera splitter (1-2 cameras side by side)
        self._camera_splitter = QSplitter(Qt.Horizontal)
        self._camera_splitter.setHandleWidth(3)
        self._main_splitter.addWidget(self._camera_splitter)

        # Data selector panel
        self._data_panel = _DataSelectorPanel()
        self._main_splitter.addWidget(self._data_panel)

        self._main_splitter.setSizes([650, 350])
        for i in range(self._main_splitter.count()):
            self._main_splitter.setCollapsible(i, False)

        body.addWidget(self._main_splitter, stretch=1)
        root.addLayout(body, stretch=1)

        # Recording indicator (floating overlay)
        self._rec_indicator = RecordingIndicator(self)

        # --- Setup bar (Start Recording / Exit) ---
        self._setup_bar = QWidget()
        self._setup_bar.setFixedHeight(44)
        sb_layout = QHBoxLayout(self._setup_bar)
        sb_layout.setContentsMargins(8, 4, 8, 4)
        sb_layout.setSpacing(8)

        sb_layout.addStretch()

        # Auto-trigger status label (between stretch and Exit)
        self._auto_status = QLabel("")
        self._auto_status.setStyleSheet(
            "color: #00cc66; font-weight: bold; font-size: 12px;"
        )
        self._auto_status.hide()
        sb_layout.addWidget(self._auto_status)

        self._exit_btn = QPushButton("Exit")
        self._exit_btn.setCursor(Qt.PointingHandCursor)
        self._exit_btn.clicked.connect(self.exit_setup_requested.emit)
        sb_layout.addWidget(self._exit_btn)

        self._start_stop_btn = QPushButton("Start Recording")
        self._start_stop_btn.setCursor(Qt.PointingHandCursor)
        self._start_stop_btn.setStyleSheet(
            "QPushButton { background: #cc3333; color: white; border: none;"
            " padding: 6px 18px; border-radius: 4px; font-weight: bold;"
            " font-size: 12px; }"
            "QPushButton:hover { background: #dd4444; }"
        )
        self._start_stop_btn.clicked.connect(self._on_start_stop_clicked)
        sb_layout.addWidget(self._start_stop_btn)

        sb_layout.addStretch()

        root.addWidget(self._setup_bar)

        # Transport bar (hidden in live/recording mode, shown in review)
        self._transport = TransportBar()
        self._transport.hide()
        self._transport.exit_review_clicked.connect(self.exit_review_requested)
        root.addWidget(self._transport)

        # Wire sidebar toggles
        self._sidebar.skeleton_toggled.connect(self._on_skeleton_toggled)
        self._sidebar.com_toggled.connect(self._on_com_toggled)
        self._sidebar.angles_toggled.connect(self._on_angles_toggled)
        self._sidebar.trail_toggled.connect(self._on_trail_toggled)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self) -> None:
        t = theme.current_theme()
        splitter_ss = (
            f"QSplitter::handle {{ background: {t['splitter']}; }}"
            f"QSplitter::handle:hover {{ background: {t['splitter_hover']}; }}"
        )
        self._main_splitter.setStyleSheet(splitter_ss)
        self._camera_splitter.setStyleSheet(splitter_ss)
        self._data_panel.setStyleSheet(
            f"background: {t['panel_bg']}; border-left: 1px solid {t['border']};"
        )
        self._setup_bar.setStyleSheet(f"background: {t['toolbar_bg']};")
        self._exit_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']}; border: none;"
            f" padding: 6px 18px; border-radius: 4px; font-size: 12px; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )

    # -- camera management ----------------------------------------------------

    def add_camera(self, camera_id: str, widget: CameraTabWidget) -> None:
        self._cameras[camera_id] = widget
        self._camera_splitter.addWidget(widget)
        widget.show()
        count = self._camera_splitter.count()
        if count > 0:
            self._camera_splitter.setSizes([1000] * count)

    def remove_camera(self, camera_id: str) -> CameraTabWidget | None:
        widget = self._cameras.pop(camera_id, None)
        if widget is not None:
            widget.setParent(None)
        return widget

    @property
    def camera_ids(self) -> list[str]:
        return list(self._cameras)

    @property
    def transport(self) -> TransportBar:
        return self._transport

    # -- data panel management ------------------------------------------------

    def add_data_widget(self, label: str, widget: QWidget) -> None:
        self._data_panel.add_widget(label, widget)

    def remove_data_widget(self, widget: QWidget) -> None:
        self._data_panel.remove_widget(widget)

    # -- setup bar controls ---------------------------------------------------

    def _on_start_stop_clicked(self) -> None:
        if self._is_recording:
            self.stop_recording_requested.emit()
        else:
            self.start_recording_requested.emit()

    def set_recording_state(self, recording: bool) -> None:
        """Update button text and REC indicator for recording state."""
        self._is_recording = recording
        if recording:
            self._start_stop_btn.setText("Stop Recording")
            self._start_stop_btn.setStyleSheet(
                "QPushButton { background: #993333; color: white; border: none;"
                " padding: 6px 18px; border-radius: 4px; font-weight: bold;"
                " font-size: 12px; }"
                "QPushButton:hover { background: #aa4444; }"
            )
            self._exit_btn.setEnabled(False)
            self._rec_indicator.start()
        else:
            self._start_stop_btn.setText("Start Recording")
            self._start_stop_btn.setStyleSheet(
                "QPushButton { background: #cc3333; color: white; border: none;"
                " padding: 6px 18px; border-radius: 4px; font-weight: bold;"
                " font-size: 12px; }"
                "QPushButton:hover { background: #dd4444; }"
            )
            self._exit_btn.setEnabled(True)
            self._rec_indicator.stop()

    # -- auto-trigger indicators -----------------------------------------------

    def set_auto_armed(self, armed: bool) -> None:
        """Show/hide green 'AUTO ARMED' text in the setup bar."""
        if armed:
            self._auto_status.setText("AUTO ARMED")
            self._auto_status.setStyleSheet(
                "color: #00cc66; font-weight: bold; font-size: 12px;"
            )
            self._auto_status.show()
        else:
            self._auto_status.hide()

    def set_auto_capture_state(self, active: bool) -> None:
        """Show orange 'AUTO-CAPTURE' during capture, disable manual buttons."""
        if active:
            self._auto_status.setText("AUTO-CAPTURE")
            self._auto_status.setStyleSheet(
                "color: #ff9933; font-weight: bold; font-size: 12px;"
            )
            self._auto_status.show()
            self._start_stop_btn.setEnabled(False)
            self._exit_btn.setEnabled(False)
        else:
            self._auto_status.hide()
            self._start_stop_btn.setEnabled(True)
            self._exit_btn.setEnabled(True)

    # -- recording indicator --------------------------------------------------

    def set_recording(self, active: bool) -> None:
        if active:
            self._rec_indicator.start()
        else:
            self._rec_indicator.stop()

    # -- review mode ----------------------------------------------------------

    def enter_review(self, total_frames: int) -> None:
        self._setup_bar.hide()
        self._transport.set_range(total_frames)
        self._transport.show()

    def exit_review(self) -> None:
        self._transport.hide()
        self._setup_bar.show()

    # -- overlay broadcasts ---------------------------------------------------

    def _on_skeleton_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_skeleton_visible(visible)

    def _on_com_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_com_visible(visible)

    def _on_angles_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_angles_visible(visible)

    def _on_trail_toggled(self, visible: bool) -> None:
        for cam in self._cameras.values():
            cam.set_trail_visible(visible)

    # -- layout override for floating indicator --------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rec_indicator.move(100, 8)
