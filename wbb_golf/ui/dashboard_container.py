"""Tiled dashboard layout replacing the old QTabWidget container."""

from __future__ import annotations

import time

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QSplitter
from PyQt5.QtCore import Qt, pyqtSignal

from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from ..camera.frame_buffer import FrameBuffer
from .cop_plot import CoPPlotWidget
from .balance_trace import BalanceTraceWidget
from .pressure_dist import PressureDistWidget
from .heat_map import HeatMapWidget
from .pressure_line import PressureLineWidget
from .camera_tab import CameraTabWidget
from .launch_monitor_tab import LaunchMonitorTab
from .dashboard_panel import DashboardPanel
from .dual_camera_view import DualCameraView
from .recording_mode_view import RecordingModeView


class DashboardContainer(QWidget):
    """Tiled dashboard layout. Same public API as VisualizationTabs."""

    camera_add_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)

        # Create all visualization widgets
        self._pressure_line = PressureLineWidget()
        self._heat_map = HeatMapWidget()
        self._pressure_trace = CoPPlotWidget()
        self._balance_trace = BalanceTraceWidget()
        self._pressure_dist = PressureDistWidget()
        self._launch_monitor = LaunchMonitorTab()

        # Multi-camera tab tracking
        self._camera_tabs: dict[str, CameraTabWidget] = {}

        # Dual-camera view (created lazily)
        self._dual_view: DualCameraView | None = None
        self._dual_created_for_review = False  # True if we created dual view just for review

        # Recording mode state
        self._recording_view: RecordingModeView | None = None
        self._recording_mode_active: bool = False
        self._widget_snapshot: list[tuple] = []  # [(widget, panel, stack_index, label)]

        # Frame buffers for recording
        self._frame_buffers: dict[str, FrameBuffer] = {}

        # --- Top row: 3 panels in a horizontal splitter ---
        self._top_splitter = QSplitter(Qt.Horizontal)
        self._top_splitter.setHandleWidth(3)
        self._top_splitter.setStyleSheet(
            "QSplitter::handle { background: #333; }"
            "QSplitter::handle:hover { background: #555; }"
        )

        # Left panel: Line of Pressure
        self._left_panel = DashboardPanel("Line of Pressure")
        self._left_panel.set_widget(self._pressure_line)
        self._top_splitter.addWidget(self._left_panel)

        # Center panel: Heat Map + camera tabs (tabbed)
        self._center_panel = DashboardPanel("Visual")
        self._center_panel.add_tab(self._heat_map, "Heat Map")
        self._center_panel.enable_add_button()
        self._center_panel.tab_add_requested.connect(self.camera_add_requested)
        self._top_splitter.addWidget(self._center_panel)

        # Right panel: Pressure Trace (CoP trail)
        self._right_panel = DashboardPanel("Pressure Trace")
        self._right_panel.set_widget(self._pressure_trace)
        self._top_splitter.addWidget(self._right_panel)

        self._top_splitter.setSizes([300, 400, 300])
        for i in range(self._top_splitter.count()):
            self._top_splitter.setCollapsible(i, False)

        # --- Bottom row: tabbed analysis panel ---
        self._bottom_panel = DashboardPanel("Analysis")
        self._bottom_panel.add_tab(self._balance_trace, "Balance")
        self._bottom_panel.add_tab(self._pressure_dist, "Pressure")
        self._bottom_panel.add_tab(self._launch_monitor, "Launch Monitor")

        # --- Vertical splitter: top (65%) / bottom (35%) ---
        self._v_splitter = QSplitter(Qt.Vertical)
        self._v_splitter.setHandleWidth(3)
        self._v_splitter.setStyleSheet(
            "QSplitter::handle { background: #333; }"
            "QSplitter::handle:hover { background: #555; }"
        )
        self._v_splitter.addWidget(self._top_splitter)
        self._v_splitter.addWidget(self._bottom_panel)
        self._v_splitter.setSizes([650, 350])
        for i in range(self._v_splitter.count()):
            self._v_splitter.setCollapsible(i, False)

        self._layout.addWidget(self._v_splitter)

    # --- Multi-camera tab management ---

    def add_camera_tab(self, camera_id: str, label: str) -> CameraTabWidget:
        """Add a new camera tab to the center panel. Returns the widget."""
        tab = CameraTabWidget(camera_id=camera_id)
        self._camera_tabs[camera_id] = tab

        if len(self._camera_tabs) >= 2 and self._dual_view is None:
            self._enter_dual_mode()
        elif self._dual_view is not None:
            self._dual_view.add_camera(camera_id, tab)
        else:
            self._center_panel.add_tab(tab, label)

        return tab

    def remove_camera_tab(self, camera_id: str) -> None:
        """Remove a camera tab from the center panel."""
        tab = self._camera_tabs.pop(camera_id, None)
        if tab is None:
            return

        # Remove frame buffer
        self._frame_buffers.pop(camera_id, None)

        if self._dual_view is not None:
            self._dual_view.remove_camera(camera_id)
            # Drop below 2 cameras — exit dual mode
            if len(self._camera_tabs) < 2:
                self._exit_dual_mode()
        else:
            self._center_panel.remove_tab(tab)

        tab.deleteLater()

    def get_camera_tab(self, camera_id: str) -> CameraTabWidget | None:
        return self._camera_tabs.get(camera_id)

    # --- Dual camera mode ---

    def _enter_dual_mode(self) -> None:
        """Move all camera tabs from the center panel into a DualCameraView."""
        self._dual_view = DualCameraView()
        for cam_id, tab in self._camera_tabs.items():
            # Remove from center panel (if it's there) without deleting
            self._center_panel.remove_tab(tab)
            self._dual_view.add_camera(cam_id, tab)
        self._center_panel.set_body_widget(self._dual_view)

    def _exit_dual_mode(self) -> None:
        """Restore remaining camera tabs back to the center panel as mini-tabs."""
        if self._dual_view is None:
            return
        # Pull cameras out of dual view
        for cam_id in list(self._dual_view.camera_ids):
            self._dual_view.remove_camera(cam_id)
        self._center_panel.restore_tabs()
        self._dual_view.deleteLater()
        self._dual_view = None
        # Re-add remaining tabs to center panel
        for cam_id, tab in self._camera_tabs.items():
            self._center_panel.add_tab(tab, cam_id)

    @property
    def dual_view(self) -> DualCameraView | None:
        return self._dual_view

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
                             world_landmarks=None) -> None:
        """Push a frame to the buffer for the given camera (if buffering)."""
        buf = self._frame_buffers.get(camera_id)
        if buf is not None:
            buf.push(image, time.monotonic(), landmarks, world_landmarks)

    # --- Recording indicator ---

    def set_recording_indicator(self, active: bool) -> None:
        if self._recording_view is not None:
            self._recording_view.set_recording(active)
        elif self._dual_view is not None:
            self._dual_view.set_recording(active)

    # --- Recording mode ---

    def enter_recording_mode(self) -> RecordingModeView:
        """Switch to dedicated recording-mode layout."""
        self._recording_mode_active = True

        # Snapshot data widget positions for later restoration
        # Each entry: (widget, panel, stack_index, label)
        self._widget_snapshot = [
            (self._pressure_line, self._left_panel, 0, "LoP"),
            (self._pressure_trace, self._right_panel, 0, "Trace"),
            (self._heat_map, self._center_panel, 0, "Heat"),
            (self._balance_trace, self._bottom_panel, 0, "Balance"),
            (self._pressure_dist, self._bottom_panel, 1, "Pressure"),
        ]

        # Create recording mode view
        self._recording_view = RecordingModeView()

        # Reparent cameras
        if self._dual_view is not None:
            for cam_id in list(self._dual_view.camera_ids):
                w = self._dual_view.remove_camera(cam_id)
                if w is not None:
                    self._recording_view.add_camera(cam_id, w)
            # Tear down dual view
            self._center_panel.restore_tabs()
            self._dual_view.deleteLater()
            self._dual_view = None
        else:
            for cam_id, tab in self._camera_tabs.items():
                self._center_panel.remove_tab(tab)
                self._recording_view.add_camera(cam_id, tab)

        # Reparent data widgets from dashboard panels to recording view
        for widget, panel, _idx, label in self._widget_snapshot:
            panel._stack.removeWidget(widget)
            self._recording_view.add_data_widget(label, widget)

        # Hide dashboard, show recording view
        self._v_splitter.hide()
        self._layout.addWidget(self._recording_view)

        return self._recording_view

    def exit_recording_mode(self) -> None:
        """Restore normal dashboard layout from recording mode."""
        if self._recording_view is None:
            return
        self._recording_mode_active = False

        # Remove data widgets from recording view, restore to panels in index order
        for widget, panel, idx, _label in self._widget_snapshot:
            self._recording_view.remove_data_widget(widget)
            panel._stack.insertWidget(idx, widget)
            widget.show()
        self._widget_snapshot.clear()

        # Remove cameras from recording view
        for cam_id in list(self._recording_view.camera_ids):
            self._recording_view.remove_camera(cam_id)

        # Restore cameras to dashboard
        if len(self._camera_tabs) >= 2:
            self._enter_dual_mode()
        else:
            for cam_id, tab in self._camera_tabs.items():
                self._center_panel.add_tab(tab, cam_id)

        # Tear down recording view, show dashboard
        self._layout.removeWidget(self._recording_view)
        self._recording_view.deleteLater()
        self._recording_view = None
        self._v_splitter.show()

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
        # Create dual view for review if one doesn't exist yet (single camera)
        if self._dual_view is None and self._camera_tabs:
            self._enter_dual_mode()
            self._dual_created_for_review = True
        if self._dual_view is not None:
            self._dual_view.enter_review(total_frames)

    def exit_review(self) -> None:
        if self._recording_view is not None:
            self._recording_view.exit_review()
            return
        if self._dual_view is not None:
            self._dual_view.exit_review()
        # If we created dual view just for review (single camera), tear it down
        if self._dual_created_for_review:
            self._dual_created_for_review = False
            if len(self._camera_tabs) < 2:
                self._exit_dual_mode()

    def show_review_frame(self, camera_id: str, image, landmarks=None) -> None:
        """Route a ReviewFrame to the correct CameraTabWidget."""
        tab = self._camera_tabs.get(camera_id)
        if tab is not None:
            tab.show_playback_frame(image)

    # --- Public API (identical to VisualizationTabs) ---

    def update(self, sample: CoPSample, phase: SwingPhase) -> None:
        """Forward data to all visualization widgets."""
        self._pressure_trace.update(sample, phase)
        self._balance_trace.update(sample)
        self._pressure_dist.update(sample)
        self._heat_map.update(sample)
        self._pressure_line.update(sample)

    def update_camera(self, camera_id: str, pose_frame, pose_result=None) -> None:
        """Route a frame to the correct camera tab."""
        tab = self._camera_tabs.get(camera_id)
        if tab is not None:
            tab.update_frame(pose_frame, pose_result)

    def show_playback_video_frame(self, frame_bgr) -> None:
        """Show playback frame on the first camera tab if available."""
        if self._camera_tabs:
            first_tab = next(iter(self._camera_tabs.values()))
            first_tab.show_playback_frame(frame_bgr)

    def add_nova_shot(self, shot) -> None:
        self._launch_monitor.add_shot(shot)

    def set_nova_connection(self, connected: bool, text: str) -> None:
        self._launch_monitor.set_connection_status(connected, text)

    def clear_all(self) -> None:
        self._pressure_trace.clear_trail()
        self._balance_trace.clear_data()
        self._pressure_dist.clear_data()
        self._heat_map.clear_data()
        self._pressure_line.clear_data()
        for tab in self._camera_tabs.values():
            tab.clear_data()
        self._launch_monitor.clear_data()
