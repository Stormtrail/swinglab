"""Dock-based dashboard layout with drag-and-drop rearrangement."""

from __future__ import annotations

import time

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QDockWidget, QMenu,
    QSizePolicy, QPushButton,
)
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt, Signal, QTimer

from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from ..camera.frame_buffer import FrameBuffer
from .balance_trace import BalanceTraceWidget
from .pressure_dist import PressureDistWidget
from .heat_map import HeatMapWidget
from .pressure_line import PressureLineWidget
from .camera_tab import CameraTabWidget
from .launch_monitor_tab import LaunchMonitorTab
from .camera_panel import CameraPanel
from .recording_mode_view import RecordingModeView
from .skeleton_view import SkeletonView
from .panel_config import save_dashboard_layout, load_dashboard_layout, delete_dashboard_layout
from .coach_panel import CoachPanel
from . import theme
from .visual_registry import VisualPanel, CLASSIC
from .panel_config import load_visual_choices, save_visual_choices

_DOCK_FEATURES = (
    QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable
)


class _UnclosableDock(QDockWidget):
    """QDockWidget that ignores close events and shows a 'Dock' button
    as a floating overlay when the panel is undocked."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(title, parent)
        self._dock_btn = QPushButton("Dock", self)
        self._dock_btn.setCursor(Qt.PointingHandCursor)
        self._dock_btn.setFixedSize(50, 22)
        self._dock_btn.clicked.connect(lambda: self.setFloating(False))
        self._dock_btn.hide()
        self.topLevelChanged.connect(self._on_float_changed)
        theme.get_notifier().theme_changed.connect(self._apply_btn_theme)
        self._apply_btn_theme()

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.setFloating(False)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        # Keep button in top-right corner
        self._dock_btn.move(self.width() - self._dock_btn.width() - 6, 4)

    def _on_float_changed(self, floating: bool) -> None:
        self._dock_btn.setVisible(floating)
        self._dock_btn.raise_()

    def _apply_btn_theme(self) -> None:
        t = theme.current_theme()
        self._dock_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: none; padding: 1px 8px; border-radius: 3px; font-size: 10px; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )


class _CameraDock(QDockWidget):
    """Closable dock widget for a camera feed.

    Instead of actually closing, emits ``close_requested`` so the
    application can tear down the camera pipeline properly.
    """

    close_requested = Signal(str)  # camera_id

    def __init__(self, camera_id: str, title: str, parent=None) -> None:
        super().__init__(title, parent)
        self._camera_id = camera_id
        self._dock_btn = QPushButton("Dock", self)
        self._dock_btn.setCursor(Qt.PointingHandCursor)
        self._dock_btn.setFixedSize(50, 22)
        self._dock_btn.clicked.connect(lambda: self.setFloating(False))
        self._dock_btn.hide()
        self.topLevelChanged.connect(self._on_float_changed)
        theme.get_notifier().theme_changed.connect(self._apply_btn_theme)
        self._apply_btn_theme()

    @property
    def camera_id(self) -> str:
        return self._camera_id

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.close_requested.emit(self._camera_id)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._dock_btn.move(self.width() - self._dock_btn.width() - 6, 4)

    def _on_float_changed(self, floating: bool) -> None:
        self._dock_btn.setVisible(floating)
        self._dock_btn.raise_()

    def _apply_btn_theme(self) -> None:
        t = theme.current_theme()
        self._dock_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: none; padding: 1px 8px; border-radius: 3px; font-size: 10px; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )


def _make_dock(title: str, object_name: str, widget: QWidget) -> _UnclosableDock:
    """Create a QDockWidget with consistent settings."""
    dock = _UnclosableDock(title)
    dock.setObjectName(object_name)
    dock.setFeatures(_DOCK_FEATURES)
    dock.setWidget(widget)
    # Allow docks to be resized very small — override content minimumSizeHint
    widget.setMinimumSize(80, 60)
    return dock


class DashboardContainer(QMainWindow):
    """Dock-based dashboard layout.  Same public API as the old QWidget version."""

    camera_add_requested = Signal()
    camera_window_closed = Signal(str)  # camera_id — emitted when user closes a camera dock
    start_recording_requested = Signal()
    stop_recording_requested = Signal()
    exit_setup_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # Behave as an embedded child widget, not a top-level window
        self.setWindowFlags(Qt.Widget)
        self.setDockNestingEnabled(True)

        # Minimal central widget — docks surround it.
        # Must not be zero-size or Qt has no area for dock drop-zone indicators.
        placeholder = QWidget()
        placeholder.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        placeholder.setMaximumHeight(4)
        self.setCentralWidget(placeholder)

        # Create all visualization widgets
        self._pressure_line = PressureLineWidget()
        self._heat_map = HeatMapWidget()
        self._balance_trace = BalanceTraceWidget()
        self._pressure_dist = PressureDistWidget()
        self._launch_monitor = LaunchMonitorTab()

        # Camera panel (always exists — control hub with sidebar + add button)
        self._camera_panel = CameraPanel()
        self._camera_panel.camera_add_requested.connect(self.camera_add_requested)

        # Skeleton-only view (stick figure on dark background)
        self._skeleton_view = SkeletonView()

        # Swing Coach panel
        self._coach_panel = CoachPanel()

        # Multi-camera tab tracking
        self._camera_tabs: dict[str, CameraTabWidget] = {}
        # Dynamic camera dock tracking
        self._camera_docks: dict[str, _CameraDock] = {}

        # Recording mode state
        self._recording_view: RecordingModeView | None = None
        self._recording_mode_active: bool = False

        # Frame buffers for recording
        self._frame_buffers: dict[str, FrameBuffer] = {}
        # Pre-roll buffers for auto-trigger (always-recording, ~3s at 30fps)
        self._preroll_buffers: dict[str, FrameBuffer] = {}

        self._visual_panels = {
            "lop": VisualPanel(CLASSIC["lop"], self._pressure_line),
            "heatmap": VisualPanel(CLASSIC["heatmap"], self._heat_map),
            "balance": VisualPanel(CLASSIC["balance"], self._balance_trace),
            "pressure": VisualPanel(CLASSIC["pressure"], self._pressure_dist),
        }
        for slot, key in load_visual_choices().items():
            if slot in self._visual_panels:
                self._visual_panels[slot].select(key)

        # --- Create 7 dock widgets ---
        self._dock_lop = _make_dock("Pressure Map", "dock_lop", self._visual_panels["lop"])
        self._dock_camera = _make_dock("Camera", "dock_camera", self._camera_panel)
        self._dock_heatmap = _make_dock("Heat Map", "dock_heatmap", self._visual_panels["heatmap"])
        self._dock_balance = _make_dock("Balance", "dock_balance", self._visual_panels["balance"])
        self._dock_pressure = _make_dock("Pressure", "dock_pressure", self._visual_panels["pressure"])
        self._dock_launch = _make_dock("Launch Monitor", "dock_launch", self._launch_monitor)
        self._dock_skeleton = _make_dock("Skeleton", "dock_skeleton", self._skeleton_view)
        self._dock_coach = _make_dock("Swing Coach", "dock_coach", self._coach_panel)

        self._all_docks: list[QDockWidget] = [
            self._dock_lop, self._dock_camera, self._dock_skeleton,
            self._dock_heatmap, self._dock_balance, self._dock_pressure,
            self._dock_launch, self._dock_coach,
        ]

        # Data-only docks (everything except camera) — used for recording mode reparenting
        self._data_docks: list[tuple[QDockWidget, QWidget, str]] = [
            (self._dock_lop, self._visual_panels["lop"], "Pressure Map"),
            (self._dock_heatmap, self._visual_panels["heatmap"], "Heat"),
            (self._dock_balance, self._visual_panels["balance"], "Balance"),
            (self._dock_pressure, self._visual_panels["pressure"], "Pressure"),
        ]

        # Saved dock state for recording mode restore
        self._saved_dock_state = None
        self._compact_dock_state = None
        self._compact_update_pending = False

        # Apply default layout
        self._apply_default_layout()

        # Wire camera panel sidebar toggles to skeleton view + all cameras
        self._camera_panel.sidebar.skeleton_toggled.connect(
            self._on_global_skeleton_toggled)
        self._camera_panel.sidebar.com_toggled.connect(
            self._on_global_com_toggled)
        self._camera_panel.sidebar.angles_toggled.connect(
            self._on_global_angles_toggled)
        self._camera_panel.sidebar.trail_toggled.connect(
            self._on_global_trail_toggled)

        # Try restoring saved layout
        saved = load_dashboard_layout()
        if saved is not None:
            self.restoreState(saved)
            # Ensure coach dock is visible — old saved layouts predate this dock
            if not self._dock_coach.isVisible():
                self._dock_coach.setVisible(True)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def _apply_default_layout(self) -> None:
        """Set the default dock arrangement."""
        # Top row: Pressure Map | Camera | Skeleton
        self.addDockWidget(Qt.TopDockWidgetArea, self._dock_lop)
        self.addDockWidget(Qt.TopDockWidgetArea, self._dock_camera)
        self.addDockWidget(Qt.TopDockWidgetArea, self._dock_skeleton)
        self.splitDockWidget(self._dock_lop, self._dock_camera, Qt.Horizontal)
        self.splitDockWidget(self._dock_camera, self._dock_skeleton, Qt.Horizontal)

        # Bottom row: Heat Map (base) + Balance + Pressure + Launch Monitor (tabified)
        self.addDockWidget(Qt.BottomDockWidgetArea, self._dock_heatmap)
        self.addDockWidget(Qt.BottomDockWidgetArea, self._dock_balance)
        self.addDockWidget(Qt.BottomDockWidgetArea, self._dock_pressure)
        self.addDockWidget(Qt.BottomDockWidgetArea, self._dock_launch)
        self.addDockWidget(Qt.BottomDockWidgetArea, self._dock_coach)
        self.tabifyDockWidget(self._dock_heatmap, self._dock_balance)
        self.tabifyDockWidget(self._dock_balance, self._dock_pressure)
        self.tabifyDockWidget(self._dock_pressure, self._dock_launch)
        self.tabifyDockWidget(self._dock_launch, self._dock_coach)
        # Raise Heat Map as the default visible tab
        self._dock_heatmap.raise_()

        # Set top row to ~65% height, bottom ~35%
        self.resizeDocks(
            [self._dock_lop, self._dock_heatmap],
            [650, 350],
            Qt.Vertical,
        )
        # Equalise top row widths
        self.resizeDocks(
            [self._dock_lop, self._dock_camera, self._dock_skeleton],
            [300, 400, 300],
            Qt.Horizontal,
        )

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QMainWindow {{ background: {t['panel_bg']}; }}"
            f"QDockWidget {{"
            f"  color: {t['text_muted']};"
            f"  font-size: 11px;"
            f"}}"
            f"QDockWidget::title {{"
            f"  background: {t['panel_bg']};"
            f"  border: 1px solid {t['border']};"
            f"  padding: 3px;"
            f"}}"
            f"QTabBar::tab {{ background: {t['surface']}; color: {t['text']};"
            f" border: 1px solid {t['border']}; padding: 5px 8px; }}"
            f"QTabBar::tab:selected {{ background: {t['button_bg']}; }}"
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._schedule_compact_update()

    def _schedule_compact_update(self) -> None:
        if not self._compact_update_pending:
            self._compact_update_pending = True
            QTimer.singleShot(0, self._sync_compact_layout)

    def _sync_compact_layout(self) -> None:
        self._compact_update_pending = False
        if self._recording_mode_active:
            return
        # In a short or narrow viewport, keep one analysis panel usable.
        # Preserve the user's normal dock layout and restore it when enlarged.
        compact = self.height() < 250 or self.width() < 650
        if compact and self._compact_dock_state is None:
            docks = [dock for dock in self._all_docks
                     if not dock.isFloating() and not dock.isHidden()]
            if len(docks) < 2:
                return
            self._compact_dock_state = self.saveState()
            first = docks[0]
            self.addDockWidget(Qt.TopDockWidgetArea, first)
            for dock in docks[1:]:
                self.addDockWidget(Qt.TopDockWidgetArea, dock)
                self.tabifyDockWidget(first, dock)
            first.raise_()
        elif self._compact_dock_state is not None and self.height() >= 280 and self.width() >= 680:
            self._leave_compact_layout()

    def _leave_compact_layout(self) -> None:
        if self._compact_dock_state is not None:
            state = self._compact_dock_state
            self._compact_dock_state = None
            self.restoreState(state)

    # --- Global overlay broadcast (sidebar → all cameras + skeleton view) ---

    def _on_global_skeleton_toggled(self, visible: bool) -> None:
        for cam in self._camera_tabs.values():
            cam.set_skeleton_visible(visible)
        self._skeleton_view.set_skeleton_visible(visible)

    def _on_global_com_toggled(self, visible: bool) -> None:
        for cam in self._camera_tabs.values():
            cam.set_com_visible(visible)
        self._skeleton_view.set_com_visible(visible)

    def _on_global_angles_toggled(self, visible: bool) -> None:
        for cam in self._camera_tabs.values():
            cam.set_angles_visible(visible)

    def _on_global_trail_toggled(self, visible: bool) -> None:
        for cam in self._camera_tabs.values():
            cam.set_trail_visible(visible)

    # --- Context menu: Panel visibility + Reset Layout ---

    def contextMenuEvent(self, event) -> None:
        t = theme.current_theme()
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; }}"
            f"QMenu::item:selected {{ background: {t['button_active']}; }}"
        )

        # Checkable toggle for each dock panel
        panels_menu = menu.addMenu("Panels")
        panels_menu.setStyleSheet(menu.styleSheet())
        for dock in self._all_docks:
            action = panels_menu.addAction(dock.windowTitle())
            action.setCheckable(True)
            action.setChecked(dock.isVisible())
            action.toggled.connect(dock.setVisible)

        menu.addSeparator()
        gallery_action = QAction("Visualization Preview…", self)
        gallery_action.triggered.connect(self.open_visualization_gallery)
        menu.addAction(gallery_action)
        studio_action = QAction("Studio visualization preset", self)
        studio_action.triggered.connect(self.use_studio_visuals)
        menu.addAction(studio_action)
        reset_action = QAction("Restore Classic Layout", self)
        reset_action.triggered.connect(self.reset_layout)
        menu.addAction(reset_action)
        menu.exec(event.globalPos())

    def use_studio_visuals(self) -> None:
        choices = {"lop": "pressure_map", "heatmap": "quadrants",
                   "balance": "foot_load", "pressure": "vertical"}
        for slot, key in choices.items():
            self._visual_panels[slot].select(key)
        save_visual_choices(choices)

    def open_visualization_gallery(self) -> None:
        from .visualization_gallery import VisualizationGallery
        dialog = VisualizationGallery(self)
        dialog.exec()

    # --- Layout persistence ---

    def save_layout(self) -> None:
        """Save the current dock layout to disk."""
        save_visual_choices({slot: panel.key for slot, panel in self._visual_panels.items()})
        save_dashboard_layout(self._compact_dock_state if self._compact_dock_state is not None else self.saveState())

    def reset_layout(self) -> None:
        """Delete saved layout and reapply the default arrangement."""
        self._leave_compact_layout()
        delete_dashboard_layout()
        for slot, panel in self._visual_panels.items():
            panel.select(CLASSIC[slot])
        save_visual_choices(dict(CLASSIC))
        # Un-float, remove, and re-dock everything
        for dock in self._all_docks:
            dock.setFloating(False)
            self.removeDockWidget(dock)
        self._apply_default_layout()
        # Ensure all are visible
        for dock in self._all_docks:
            dock.setVisible(True)
        self._schedule_compact_update()

    # --- Camera panel property ---

    @property
    def camera_panel(self) -> CameraPanel:
        return self._camera_panel

    # --- Multi-camera tab management ---

    def add_camera_tab(self, camera_id: str, label: str) -> CameraTabWidget:
        """Open a camera in its own dock widget. Returns the tab widget."""
        self._leave_compact_layout()
        tab = CameraTabWidget(camera_id=camera_id)
        tab.setMinimumSize(80, 60)

        dock = _CameraDock(camera_id, label)
        dock.setObjectName(f"dock_cam_{camera_id}")
        dock.setFeatures(
            QDockWidget.DockWidgetMovable
            | QDockWidget.DockWidgetFloatable
            | QDockWidget.DockWidgetClosable
        )
        dock.setWidget(tab)
        dock.close_requested.connect(self.camera_window_closed)

        # Place in the top row, split horizontally next to the last camera
        # dock (or the Camera control hub if this is the first camera).
        if self._camera_docks:
            last_dock = list(self._camera_docks.values())[-1]
            self.splitDockWidget(last_dock, dock, Qt.Horizontal)
        else:
            self.splitDockWidget(self._dock_camera, dock, Qt.Horizontal)

        self._camera_tabs[camera_id] = tab
        self._camera_docks[camera_id] = dock
        self._all_docks.append(dock)
        self._schedule_compact_update()
        return tab

    def remove_camera_tab(self, camera_id: str) -> None:
        """Remove a camera tab and its dock widget."""
        self._leave_compact_layout()
        self._camera_tabs.pop(camera_id, None)
        self._frame_buffers.pop(camera_id, None)
        dock = self._camera_docks.pop(camera_id, None)
        if dock is not None:
            if dock in self._all_docks:
                self._all_docks.remove(dock)
            self.removeDockWidget(dock)
            dock.deleteLater()
        self._schedule_compact_update()

    def get_camera_tab(self, camera_id: str) -> CameraTabWidget | None:
        return self._camera_tabs.get(camera_id)

    # --- Frame buffering ---

    def start_frame_buffering(self) -> None:
        """Create and start FrameBuffers for all active cameras."""
        for cam_id in self._camera_tabs:
            buf = FrameBuffer()
            buf.start_recording()
            self._frame_buffers[cam_id] = buf

    def stop_frame_buffering(self) -> dict[str, list]:
        """Stop all buffers and return their snapshots."""
        result = {}
        for cam_id, buf in self._frame_buffers.items():
            result[cam_id] = buf.stop_recording()
        self._frame_buffers.clear()
        return result

    def push_frame_to_buffer(self, camera_id: str, image, landmarks=None,
                             world_landmarks=None, timestamp: float | None = None) -> None:
        """Push a frame to the buffer for the given camera (if buffering)."""
        frame_time = time.monotonic() if timestamp is None else timestamp
        buf = self._frame_buffers.get(camera_id)
        if buf is not None:
            buf.push(image, frame_time, landmarks, world_landmarks)
        # Also push to pre-roll buffer if active
        pr = self._preroll_buffers.get(camera_id)
        if pr is not None:
            pr.push(image, frame_time, landmarks, world_landmarks)

    # --- Pre-roll buffering (for auto-trigger) ---

    def start_preroll_buffering(self) -> None:
        """Create always-recording FrameBuffers (~3 s at 30 fps) for all cameras."""
        for cam_id in self._camera_tabs:
            buf = FrameBuffer(capacity=90)
            buf.start_recording()
            self._preroll_buffers[cam_id] = buf

    def stop_preroll_buffering(self) -> None:
        """Stop and discard all pre-roll buffers."""
        for buf in self._preroll_buffers.values():
            buf.stop_recording()
        self._preroll_buffers.clear()

    def snapshot_preroll(self) -> dict[str, list]:
        """Return current pre-roll contents without stopping the buffers."""
        result = {}
        for cam_id, buf in self._preroll_buffers.items():
            result[cam_id] = list(buf._buffer)
        return result

    def inject_preroll_into_buffers(self, preroll: dict[str, list]) -> None:
        """Prepend pre-roll frames into active recording buffers."""
        for cam_id, frames in preroll.items():
            buf = self._frame_buffers.get(cam_id)
            if buf is not None:
                buf.prepend_preroll(frames)

    # --- Recording indicator ---

    def set_recording_indicator(self, active: bool) -> None:
        if self._recording_view is not None:
            self._recording_view.set_recording(active)
        else:
            self._camera_panel.set_recording(active)

    # --- Recording mode ---

    def enter_recording_mode(self) -> RecordingModeView:
        """Switch to dedicated recording-mode layout."""
        self._recording_mode_active = True
        self._leave_compact_layout()

        # Save current dock state for restoration
        self._saved_dock_state = self.saveState()

        # Create recording mode view
        self._recording_view = RecordingModeView()
        self._recording_view.start_recording_requested.connect(
            self.start_recording_requested)
        self._recording_view.stop_recording_requested.connect(
            self.stop_recording_requested)
        self._recording_view.exit_setup_requested.connect(
            self.exit_setup_requested)

        # Reparent cameras from their docks to RecordingModeView
        for cam_id, dock in list(self._camera_docks.items()):
            tab = self._camera_tabs.get(cam_id)
            if tab is not None:
                dock.setWidget(None)
                self._recording_view.add_camera(cam_id, tab)

        # Reparent data widgets from docks to recording view
        for dock, widget, label in self._data_docks:
            dock.setWidget(None)
            self._recording_view.add_data_widget(label, widget)

        # Hide all docks
        for dock in self._all_docks:
            dock.hide()

        # Set recording view as central widget
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._recording_view)
        self.setCentralWidget(container)

        return self._recording_view

    def exit_recording_mode(self) -> None:
        """Restore normal dashboard layout from recording mode."""
        if self._recording_view is None:
            return
        self._recording_mode_active = False

        # Remove data widgets from recording view, restore to their docks
        for dock, widget, _label in self._data_docks:
            self._recording_view.remove_data_widget(widget)
            dock.setWidget(widget)
            widget.show()

        # Remove cameras from recording view, restore to their camera docks
        for cam_id in list(self._recording_view.camera_ids):
            tab = self._recording_view.remove_camera(cam_id)
            if tab is not None:
                dock = self._camera_docks.get(cam_id)
                if dock is not None:
                    dock.setWidget(tab)
                    tab.show()

        # Reset central widget to minimal placeholder
        placeholder = QWidget()
        placeholder.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        placeholder.setMaximumHeight(4)
        self.setCentralWidget(placeholder)

        # Tear down recording view
        self._recording_view.deleteLater()
        self._recording_view = None

        # Show all docks and restore saved state
        for dock in self._all_docks:
            dock.show()
        if self._saved_dock_state is not None:
            self.restoreState(self._saved_dock_state)
            self._saved_dock_state = None
        self._schedule_compact_update()

    @property
    def recording_view(self) -> RecordingModeView | None:
        return self._recording_view

    @property
    def is_recording_mode(self) -> bool:
        return self._recording_mode_active

    # --- Review mode ---

    def enter_review(self, total_frames: int) -> None:
        if self._recording_view is not None:
            self._recording_view.enter_review(total_frames)
            return
        self._camera_panel.enter_review(total_frames)

    def exit_review(self) -> None:
        if self._recording_view is not None:
            self._recording_view.exit_review()
            return
        self._camera_panel.exit_review()

    def show_review_frame(self, camera_id: str, image, landmarks=None) -> None:
        """Route a ReviewFrame to the correct CameraTabWidget."""
        tab = self._camera_tabs.get(camera_id)
        if tab is not None:
            tab.show_playback_frame(image, landmarks=landmarks)

    # --- Public API (identical to VisualizationTabs) ---

    def update(self, sample: CoPSample, phase: SwingPhase) -> None:
        """Forward data to all visualization widgets."""
        for panel in self._visual_panels.values():
            panel.update_sample(sample, phase)

    def mark_invalid(self, timestamp):
        for panel in self._visual_panels.values():
            panel.mark_gap(timestamp)

    def update_camera(self, camera_id: str, pose_frame, pose_result=None) -> None:
        """Route a frame to the correct camera tab and skeleton view."""
        tab = self._camera_tabs.get(camera_id)
        if tab is not None:
            tab.update_frame(pose_frame, pose_result)
        # Forward landmarks to skeleton-only view
        if pose_frame.landmarks:
            self._skeleton_view.update_pose(pose_frame.landmarks, pose_result)

    def update_camera_stats(self, camera_id: str, stats) -> None:
        """Route capture health stats to the correct camera tab."""
        tab = self._camera_tabs.get(camera_id)
        if tab is not None:
            tab.update_stats(stats)

    def show_playback_video_frame(self, frame_bgr) -> None:
        """Show playback frame on the first camera tab if available."""
        if self._camera_tabs:
            first_tab = next(iter(self._camera_tabs.values()))
            first_tab.show_playback_frame(frame_bgr)

    def add_nova_shot(self, shot, recording_tag: str | None = None) -> None:
        self._launch_monitor.add_shot(shot, recording_tag=recording_tag)

    def tag_last_nova_shot(self, recording_tag: str) -> None:
        self._launch_monitor.tag_last_shot(recording_tag)

    def set_nova_connection(self, connected: bool, text: str) -> None:
        self._launch_monitor.set_connection_status(connected, text)

    @property
    def launch_monitor(self) -> LaunchMonitorTab:
        return self._launch_monitor

    @property
    def coach_panel(self) -> CoachPanel:
        return self._coach_panel

    def clear_all(self) -> None:
        for panel in self._visual_panels.values():
            panel.clear_data()
        for tab in self._camera_tabs.values():
            tab.clear_data()
        self._launch_monitor.clear_data()
