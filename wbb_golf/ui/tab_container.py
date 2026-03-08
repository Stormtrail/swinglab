"""Tab container holding all visualization widgets."""

from PySide6.QtWidgets import QTabWidget

from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from .cop_plot import CoPPlotWidget
from .balance_trace import BalanceTraceWidget
from .pressure_dist import PressureDistWidget
from .heat_map import HeatMapWidget
from .pressure_line import PressureLineWidget
from .camera_tab import CameraTabWidget
from .launch_monitor_tab import LaunchMonitorTab


class VisualizationTabs(QTabWidget):
    """QTabWidget holding the visualization tabs.

    Always buffers data in all widgets, but only triggers pyqtgraph
    rendering on the currently visible tab (each widget checks isVisible()).
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        self._pressure_trace = CoPPlotWidget()
        self._balance_trace = BalanceTraceWidget()
        self._pressure_dist = PressureDistWidget()
        self._heat_map = HeatMapWidget()
        self._pressure_line = PressureLineWidget()
        self._camera_tab = CameraTabWidget()
        self._launch_monitor = LaunchMonitorTab()

        self.addTab(self._pressure_trace, "Pressure Trace")
        self.addTab(self._balance_trace, "Balance Trace")
        self.addTab(self._pressure_dist, "Pressure Distrib.")
        self.addTab(self._heat_map, "Heat Map")
        self.addTab(self._pressure_line, "Line of Pressure")
        self.addTab(self._camera_tab, "Camera / Pose")
        self.addTab(self._launch_monitor, "Launch Monitor")

    def update(self, sample: CoPSample, phase: SwingPhase) -> None:
        """Forward data to all tabs (each decides whether to render)."""
        self._pressure_trace.update(sample, phase)
        self._balance_trace.update(sample)
        self._pressure_dist.update(sample)
        self._heat_map.update(sample)
        self._pressure_line.update(sample)

    def update_camera(self, pose_frame, pose_result=None) -> None:
        """Forward camera frame and pose result to the camera tab."""
        self._camera_tab.update_frame(pose_frame, pose_result)

    def show_playback_video_frame(self, frame_bgr) -> None:
        """Display a video frame during playback in the camera tab."""
        self._camera_tab.show_playback_frame(frame_bgr)

    def add_nova_shot(self, shot) -> None:
        """Forward a Nova shot to the launch monitor tab."""
        self._launch_monitor.add_shot(shot)

    def set_nova_connection(self, connected: bool, text: str) -> None:
        """Update launch monitor connection status."""
        self._launch_monitor.set_connection_status(connected, text)

    def clear_all(self) -> None:
        """Reset all tabs for a new session."""
        self._pressure_trace.clear_trail()
        self._balance_trace.clear_data()
        self._pressure_dist.clear_data()
        self._heat_map.clear_data()
        self._pressure_line.clear_data()
        self._camera_tab.clear_data()
        self._launch_monitor.clear_data()
