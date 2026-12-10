"""Main application window composing all widgets with a QTimer update loop."""

from bisect import bisect_left
import glob
import logging
import math
import os
import sys
import time

log = logging.getLogger("shanktuary.main")

from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFileDialog, QDialog, QPushButton, QMessageBox, QScrollArea, QFrame
from PySide6.QtCore import Qt, QTimer

from ..board.base import (
    BoardBackend, SensorReading, TareOffsets,
    BoardOrientation, get_board_dimensions, remap_for_orientation, is_unloaded_for_tare,
)
from ..board.simulator import SimulatorBackend
from ..board.dual_wbb_backend import DualWbbBackend
from ..processing.cop import CoPCalculator, CoPSample, InvalidCoPSample, BodyWeightNormalizer, CoPStabilityMetric
from ..processing.swing import SwingDetector, SwingPhase
from ..processing.velocity import VelocityCalculator
from ..processing.stance import StanceCalibrator, CalibrationState
from ..processing.compression import CompressionCalculator
from ..processing.torque import TorqueCalculator
from ..recording.recorder import SwingRecorder, get_data_dir
from ..recording.loader import load_recording
from ..recording.synchronization import load_sync_metadata
from ..recording.folder_observer import ReplayFolderObserver
from ..export import TRCWriter, KVAWriter
from .dashboard_container import DashboardContainer
from .key_metrics_bar import KeyMetricsBar
from .weight_bars import WeightBarsWidget
from .controls import ControlsWidget
from .playback import PlaybackController
from .review_controller import ReviewController
from . import theme

# Optional camera dependencies
_CAMERA_AVAILABLE = False
try:
    from ..camera.capture import CameraCaptureThread, PoseFrame
    from ..camera.pose_processor import PoseProcessor
    from ..camera.video_recorder import VideoRecorder
    from ..camera.camera_manager import CameraManager
    from .camera_settings_dialog import CameraSettingsDialog
    _CAMERA_AVAILABLE = True
except ImportError:
    pass

# Optional Nova launch monitor dependencies
_NOVA_AVAILABLE = False
try:
    from ..launch_monitor.connection import NovaConnectionThread
    from ..launch_monitor.data_types import NovaShot
    from ..launch_monitor.shot_recorder import ShotRecorder
    from ..launch_monitor.udp_trigger import NovaUDPTriggerThread
    _NOVA_AVAILABLE = True
except ImportError:
    pass

# Optional audio trigger dependencies
_AUDIO_AVAILABLE = False
try:
    from ..audio.trigger import AudioTriggerThread, AudioTriggerConfig
    _AUDIO_AVAILABLE = True
except ImportError:
    pass

from ..recording.cop_preroll import CoPPreRollBuffer

# Optional OBS overlay
_OBS_AVAILABLE = False
_OBS_IMPORT_ERROR: str | None = None
try:
    from ..obs.server import OBSOverlayServer
    _OBS_AVAILABLE = True
except ImportError as _obs_err:
    _OBS_IMPORT_ERROR = str(_obs_err)
    log.warning(
        "OBS overlay unavailable — import failed: %s. "
        "Install the 'websockets' package (pip install 'websockets>=13.0') "
        "to enable the OBS browser-source overlay.",
        _obs_err,
    )

# Swing Coach
from ..coach.collector import SwingCoachCollector
from ..coach.analyzer import SwingAnalyzer
from ..coach.profiles import ProfileStore


class MainWindow(QMainWindow):
    """Top-level window: tiled dashboard + key metrics bar + controls, polled at 60 Hz."""

    UPDATE_INTERVAL_MS = 16  # ~60 Hz

    def __init__(self, backend: BoardBackend | None = None,
                 playback_file: str | None = None):
        super().__init__()
        self.setWindowTitle("SwingLab 1.2")
        self.setMinimumSize(640, 360)
        available = self.screen().availableGeometry()
        self.resize(max(640, min(1280, available.width() - 24)),
                    max(360, min(800, available.height() - 48)))

        self._backend = backend
        self._last_force_received = time.monotonic()
        self._cop_calc = CoPCalculator()
        self._swing_detector = SwingDetector()
        self._velocity_calc = VelocityCalculator()
        self._stance_calib = StanceCalibrator()
        self._compression_calc = CompressionCalculator()
        self._torque_calc = TorqueCalculator()
        self._bw_norm = BodyWeightNormalizer()
        self._bw_profile_id: str | None = None
        self._cop_stability = CoPStabilityMetric(window=3000, duration_s=15.0)
        self._recorder: SwingRecorder | None = None
        self._playback: PlaybackController | None = None
        self._camera_mgr: CameraManager | None = None if not _CAMERA_AVAILABLE else None
        self._next_device_index: int = 0
        self._video_recorders: dict[str, VideoRecorder] = {}  # camera_id -> recorder
        self._video_reader = None  # cv2.VideoCapture for playback
        self._nova_thread = None
        self._shot_recorder: ShotRecorder | None = None if not _NOVA_AVAILABLE else None
        self._last_nova_values: dict = {}
        self._last_pose_values: dict = {}
        self._review_ctrl: ReviewController | None = None
        self._review_force_samples: list | None = None

        # Auto-trigger state
        self._udp_trigger: NovaUDPTriggerThread | None = None if _NOVA_AVAILABLE else None
        self._audio_trigger: AudioTriggerThread | None = None if _AUDIO_AVAILABLE else None
        self._cop_preroll: CoPPreRollBuffer | None = None
        self._auto_capture_timer: QTimer | None = None
        self._auto_capture_active: bool = False
        self._nova_connected: bool = False

        # Tare state — auto-tare fires on first readings from a new board
        # connection, zeroing out resting sensor offsets that would otherwise
        # appear as phantom 15-20% pressure on one side (SHA-36).
        self._tare_offsets: "TareOffsets | None" = None
        self._tare_collecting: bool = False
        self._tare_samples: list = []
        self._auto_tare_pending: bool = True  # triggers on first backend read

        # Board orientation
        from .settings_config import load_settings
        self._settings = load_settings()
        self._orientation = BoardOrientation(
            self._settings.get("board_orientation", "landscape"))
        w, l = get_board_dimensions(self._orientation)
        self._cop_calc = CoPCalculator(board_width=w, board_length=l)
        self._torque_calc = TorqueCalculator(board_width=w, board_length=l)

        # Camera/Nova/Audio active tracking (for settings dialog)
        self._camera_active: bool = False
        self._nova_active: bool = False
        self._audio_trigger_active: bool = False

        # Review/playback guard — suppresses live camera frames during review
        self._in_review: bool = False

        # Replay folder observer (SHA-26)
        self._folder_observer: ReplayFolderObserver | None = None

        # OBS overlay server
        self._obs: OBSOverlayServer | None = None
        if _OBS_AVAILABLE:
            self._obs = OBSOverlayServer()
            self._obs.start()

        # Player profiles
        self._profile_store = ProfileStore()

        # Swing Coach
        self._coach_collector = SwingCoachCollector()
        self._coach_analyzer = SwingAnalyzer()
        self._coach_collector.swing_complete.connect(self._coach_analyzer.analyze)
        self._coach_analyzer.analysis_ready.connect(self._on_coach_analysis)

        # Apply active profile to analyzer + collector
        self._apply_profile(self._profile_store.active)

        # --- Widgets ---
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(4)

        self._controls = ControlsWidget()
        main_layout.addWidget(self._controls)

        # Update banner (hidden by default)
        self._update_banner = QPushButton("")
        self._update_banner.setCursor(Qt.PointingHandCursor)
        self._update_banner.setStyleSheet(
            "QPushButton { background: #1a3a1a; color: #66cc66; border: 1px solid #336633;"
            " padding: 6px 12px; border-radius: 4px; font-size: 12px; text-align: left; }"
            "QPushButton:hover { background: #224422; }"
        )
        self._update_banner.hide()
        self._update_banner.clicked.connect(self._on_update_clicked)
        main_layout.addWidget(self._update_banner)
        self._update_manifest: dict | None = None

        self._key_metrics = KeyMetricsBar()
        main_layout.addWidget(self._key_metrics)

        body = QHBoxLayout()
        body.setSpacing(4)
        main_layout.addLayout(body, stretch=1)

        # Left drawer (hidden by default) — wraps WeightBarsWidget
        self._weight_bars = WeightBarsWidget()
        self._details_drawer = QScrollArea()
        self._details_drawer.setObjectName("detailsDrawer")
        self._details_drawer.setFixedWidth(300)
        self._details_drawer.setWidgetResizable(True)
        self._details_drawer.setFrameShape(QFrame.Shape.NoFrame)
        self._details_drawer.setWidget(self._weight_bars)
        self._weight_bars.close_requested.connect(lambda: self._on_details_toggle(False))
        self._details_drawer.setVisible(False)
        body.addWidget(self._details_drawer)

        # Tiled dashboard
        self._viz_tabs = DashboardContainer()
        body.addWidget(self._viz_tabs, stretch=1)

        # "+" button in center panel → add another camera
        self._viz_tabs.camera_add_requested.connect(self._on_add_camera)
        self._viz_tabs.camera_window_closed.connect(self._on_camera_remove)

        # --- Signals ---
        self._controls.record_clicked.connect(self._on_record)
        self._controls.playback_clicked.connect(self._on_playback)
        self._controls.calibrate_clicked.connect(self._on_calibrate)
        self._controls.details_clicked.connect(self._on_details_toggle)
        self._controls.settings_clicked.connect(self._on_settings)
        self._controls.obs_clicked.connect(self._on_obs_settings)

        # Coach panel settings + profile switching (from controls bar and coach panel)
        self._controls.add_player_clicked.connect(self._on_add_player)
        self._controls.profile_switched.connect(self._on_profile_switched)
        self._viz_tabs.coach_panel.settings_requested.connect(self._on_coach_settings)
        self._viz_tabs.coach_panel.profile_switched.connect(self._on_profile_switched)
        self._viz_tabs.coach_panel.add_player_requested.connect(self._on_add_player)
        self._refresh_profile_ui()

        # Shot history replay + Nova connect from Launch Monitor tab
        self._viz_tabs.launch_monitor.replay_requested.connect(self._start_playback)
        self._viz_tabs.launch_monitor.nova_connect_requested.connect(self._on_nova_toggle)

        # Recording view signals (forwarded through DashboardContainer)
        self._viz_tabs.start_recording_requested.connect(self._on_start_recording)
        self._viz_tabs.stop_recording_requested.connect(self._on_stop_record)
        self._viz_tabs.exit_setup_requested.connect(self._on_exit_setup)

        # --- Timer ---
        self._timer = QTimer()
        # Coarse timers can wake early. Use precise scheduling for acquisition
        # while retaining the existing nominal UI update interval.
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)

        # --- Theme ---
        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

        # Apply saved benchmark settings
        if self._settings.get("show_benchmarks", False):
            self._apply_benchmarks(
                True,
                self._settings.get("benchmark_gender", "male"),
                self._settings.get("benchmark_handicap", 15),
            )

        # First-launch wizard
        if not self._settings.get("first_launch_done", False):
            from .first_launch_dialog import FirstLaunchDialog
            from .settings_config import save_settings
            dlg = FirstLaunchDialog(self)
            dlg.pair_requested.connect(self._on_pair)
            dlg.connect_requested.connect(self._on_connect)
            dlg.camera_requested.connect(lambda: self._on_camera_toggle(True))
            dlg.nova_requested.connect(lambda: self._on_nova_toggle(True))
            dlg.exec()
            self._settings["first_launch_done"] = True
            save_settings(self._settings)

        # Background update check
        from ..updater import UpdateChecker
        self._update_checker = UpdateChecker()
        self._update_checker.check_async(self._on_update_check_result)

        # Auto-start if backend provided
        if self._backend:
            self._start_backend(self._backend)

        # Replay folder observer (auto-play new recordings)
        if self._settings.get("auto_replay", False):
            self._start_folder_observer()

        # Auto-start playback if file provided
        if playback_file:
            self._start_playback(playback_file)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setPalette(theme.widget_palette())
        self.setStyleSheet(
            f"QMainWindow {{ background: {t['window_bg']}; color: {t['text']}; }}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 5px 10px; border-radius: 4px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QPushButton:checked {{ background: {t['button_active']}; }}"
            f"QPushButton:focus {{ border: 2px solid {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
        )
        self._details_drawer.setStyleSheet(
            f"QScrollArea#detailsDrawer {{ background: {t['panel_bg']}; border: 1px solid {t['border']};"
            f" border-radius: 6px; }}"
        )
        self._weight_bars.setStyleSheet(f"WeightBarsWidget {{ background: {t['panel_bg']}; }}")

    def _start_backend(self, backend: BoardBackend, kind: str | None = None) -> None:
        previous = self._backend
        # Open a candidate before retiring the working source. A failed
        # connection must not replace an active simulator or board.
        if hasattr(backend, "orientation"):
            backend.orientation = self._orientation
        try:
            if not backend.is_open:
                backend.open()
        except Exception:
            try:
                backend.close()
            except Exception:
                log.exception("Could not close unsuccessful board candidate")
            raise
        if self._playback:
            self._playback.stop()
            self._playback = None
        if previous is not None and previous is not backend and previous.is_open:
            previous.close()
        self._backend = backend
        self._last_force_received = time.monotonic()
        self._controls.set_data_state("Waiting for force data")
        self._viz_tabs.clear_all()
        self._reset_measurements()
        is_simulator = isinstance(backend, SimulatorBackend)
        # All new connections get independent tare state.
        self._auto_tare_pending = not is_simulator
        self._tare_offsets = None
        self._tare_collecting = False
        self._tare_samples = []
        if self._cop_preroll is not None:
            self._cop_preroll.clear()

        kind = kind or ("Simulator" if is_simulator else "Board")
        self._controls.set_status(f"{kind} active", "#00cc66")

        if not self._timer.isActive():
            self._timer.start(self.UPDATE_INTERVAL_MS)

    def _on_pair(self) -> None:
        if sys.platform == "win32":
            from .pair_dialog import PairDialog
            dlg = PairDialog(self)
            dlg.exec()
        else:
            self._controls.set_status(
                "Use your OS Bluetooth settings to pair", "orange"
            )

    def _connect_dual_wbb(self, board_a: "BoardBackend",
                           board_b: "BoardBackend") -> None:
        """Run the board assignment dialog and start a DualWbbBackend."""
        from .board_assign_dialog import BoardAssignDialog
        from ..board.dual_wbb_backend import DualWbbBackend

        transferred = False
        try:
            board_a.open()
            board_b.open()
            dlg = BoardAssignDialog(board_a, board_b, parent=self)
            if dlg.exec() == BoardAssignDialog.Accepted:
                backend = DualWbbBackend(dlg.left_backend, dlg.right_backend)
                self._start_backend(backend, "Dual WBB")
                transferred = True
            else:
                self._controls.set_status("Board assignment cancelled", "orange")
        finally:
            if not transferred:
                for board in (board_a, board_b):
                    try:
                        board.close()
                    except Exception:
                        log.exception("Could not close unused board candidate")

    def _on_connect(self) -> None:
        if self._recorder is not None:
            self._controls.set_status("Stop recording before changing boards", "orange")
            return
        log.info("Connect requested — scanning for boards")
        try:
            # Try DIY force plate first (ESP32 serial)
            from ..board.serial_backend import SerialBackend, find_esp32_port
            port = find_esp32_port()
            if port is not None:
                log.info("ESP32 found on %s", port)
                backend = SerialBackend()
                self._start_backend(backend)
                self._controls.set_status("Force plate active", "#00cc66")
                return
        except ImportError:
            log.debug("pyserial not installed, skipping ESP32")
        except Exception as e:
            log.debug("ESP32 scan failed: %s", e)

        try:
            if sys.platform == "linux":
                from ..board.evdev_backend import EvdevBackend, enumerate_board_devices
                paths = enumerate_board_devices()
                log.info("evdev: found %d WBB device(s)", len(paths))
                if len(paths) >= 2:
                    board_a = EvdevBackend(device_path=paths[0])
                    board_b = EvdevBackend(device_path=paths[1])
                    self._connect_dual_wbb(board_a, board_b)
                    return
                backend = EvdevBackend()
            else:
                from ..board.hid_backend import HidBackend, enumerate_boards
                devices = enumerate_boards()
                log.info("HID: found %d WBB device(s)", len(devices))
                if len(devices) >= 2:
                    board_a = HidBackend(device_path=devices[0]["path"])
                    board_b = HidBackend(device_path=devices[1]["path"])
                    self._connect_dual_wbb(board_a, board_b)
                    return
                backend = HidBackend()
            self._start_backend(backend)
        except Exception as e:
            log.error("Board connection failed: %s", e, exc_info=True)
            self._controls.set_status(f"Error: {e}", "#cc3333")

    def _on_record(self) -> None:
        """Enter recording studio (setup/preview) — does NOT start recording."""
        if self._viz_tabs.is_recording_mode:
            return  # Already in recording mode
        rv = self._viz_tabs.enter_recording_mode()
        rv.exit_review_requested.connect(self._exit_review)
        self._controls.set_recording(True)
        self._controls.set_status("Recording studio — preview", "#cccc00")
        # Start pre-roll buffering for auto-trigger
        self._start_preroll()
        # Show AUTO ARMED if Nova is connected
        if self._nova_connected:
            rv.set_auto_armed(True)

    def _on_start_recording(self) -> None:
        """User clicked Start Recording inside the recording view."""
        if self._recorder is not None:
            return  # Already recording
        try:
            self._begin_capture("manual")
        except Exception as exc:
            log.exception("Could not start manual capture")
            self._finish_capture()
            self._controls.set_status(f"Recording failed: {exc}", "#cc3333")
            return
        self._controls.set_status("Recording...", "#cc3333")
        rv = self._viz_tabs.recording_view
        if rv is not None:
            rv.set_recording_state(True)

    def _begin_capture(self, mode: str, cop_preroll=(), frame_preroll=None) -> None:
        recorder = SwingRecorder()
        recorder.start(capture_mode=mode)
        self._recorder = recorder
        recorder.set_capture_context(
            backend=type(self._backend).__name__ if self._backend is not None else None,
            load_units="kg", orientation=self._orientation.value,
            bodyweight_kg=self._bw_norm.bodyweight_kg if self._bw_norm.is_calibrated else None,
            sensor_noise_floor_kg=self._cop_calc.noise_floor_kg,
        )
        if isinstance(self._backend, DualWbbBackend):
            recorder.set_capture_context(board_diagnostics_start=self._backend.diagnostics())
        frame_preroll = frame_preroll or {}
        for buffered in cop_preroll:
            recorder.write(buffered.sample, compression=buffered.compression,
                           torque=buffered.torque, impact_detected=buffered.impact_detected)
        self._viz_tabs.start_frame_buffering()
        if frame_preroll:
            self._viz_tabs.inject_preroll_into_buffers(frame_preroll)
        if self._camera_mgr and _CAMERA_AVAILABLE and recorder.timestamp_tag:
            for cam_id, slot in self._camera_mgr.slots.items():
                if slot.thread is None:
                    continue
                try:
                    video = VideoRecorder(get_data_dir(), fps=self._camera_mgr.get_fps(cam_id))
                    suffix = f"_{cam_id}" if len(self._camera_mgr.slots) > 1 else ""
                    video_path = video.start(recorder.timestamp_tag + suffix)
                    self._video_recorders[cam_id] = video
                    recorder.register_video(cam_id, video_path)
                    for frame in frame_preroll.get(cam_id, []):
                        video.write(frame.image)
                        recorder.add_video_frame(cam_id, frame.timestamp)
                except Exception:
                    recorder.note_companion_error(f"camera_start:{cam_id}")
                    log.exception("Could not initialize camera recording %s", cam_id)

    def _finish_capture(self):
        # Close video and shot companions before publishing the force sidecar's
        # final completion marker. All stop paths share this ordering.
        if self._auto_capture_timer is not None:
            self._auto_capture_timer.stop()
            self._auto_capture_timer = None
        self._auto_capture_active = False
        recorder = self._recorder
        vid_count = 0
        for camera_id, video in self._video_recorders.items():
            try:
                video.stop()
                vid_count += 1
            except Exception:
                if recorder is not None:
                    recorder.note_companion_error(f"camera_stop:{camera_id}")
                log.exception("Could not finalize camera recording %s", camera_id)
        self._video_recorders.clear()
        shots_path = None
        if self._shot_recorder is not None:
            try:
                shots_path = self._shot_recorder.stop()
            except Exception:
                if recorder is not None:
                    recorder.note_companion_error("shot_stop")
                log.exception("Could not finalize shot recording")
        self._shot_recorder = None
        if recorder is None:
            return None, None, vid_count, shots_path
        if isinstance(self._backend, DualWbbBackend):
            recorder.set_capture_context(board_diagnostics_end=self._backend.diagnostics())
        try:
            path = recorder.stop()
        finally:
            self._recorder = None
        return path, recorder.timestamp_tag, vid_count, shots_path

    def _on_exit_setup(self) -> None:
        """User clicked Exit in recording studio without recording."""
        if self._recorder is not None:
            return  # Don't exit while recording is active
        self._stop_preroll()
        self._viz_tabs.exit_recording_mode()
        self._controls.set_recording(False)
        self._controls.set_status("Live", "#00cc66")

    def _on_stop_record(self) -> None:
        if self._recorder:
            path, ts_tag, vid_count, shots_path = self._finish_capture()

            # Update recording view button state
            rv = self._viz_tabs.recording_view
            if rv is not None:
                rv.set_recording_state(False)

            # Stop frame buffering and enter review within recording mode
            buffers = self._viz_tabs.stop_frame_buffering()
            has_frames = any(len(b) > 0 for b in buffers.values())
            if has_frames:
                self._save_kinovea_exports(buffers, ts_tag)
                self._review_force_samples = load_recording(path) if path else None
                self._enter_review_from_buffers(buffers)
            else:
                # No frames to review — exit recording mode immediately
                self._viz_tabs.exit_recording_mode()
                self._controls.set_recording(False)

            msg = f"Saved: {path}"
            if vid_count:
                msg += f" + {vid_count} video(s)"
            if shots_path:
                msg += " + shots"
            self._controls.set_status(msg, "#cccc00")

    def _save_kinovea_exports(self, buffers: dict, ts_tag: str | None) -> None:
        """Auto-save TRC and KVA files alongside the recording."""
        if not ts_tag:
            return
        data_dir = get_data_dir()
        multi = len(buffers) > 1
        trc_writer = TRCWriter(data_dir)
        kva_writer = KVAWriter(data_dir)
        for cam_id, frames in buffers.items():
            suffix = f"_{cam_id}" if multi else ""
            if not frames:
                continue
            trc_path = trc_writer.write(frames, ts_tag, camera_suffix=suffix)
            if trc_path:
                log.info("TRC saved: %s", trc_path)
            # KVA: export annotations and club-head trails from the camera tab
            cam_tab = self._viz_tabs.get_camera_tab(cam_id)
            annotations = []
            trail_store = None
            if cam_tab is not None:
                canvas = getattr(cam_tab, "_canvas", None)
                if canvas is not None:
                    annotations = canvas.annotation_store.annotations
                trail_store = getattr(cam_tab, "_trail_store", None)
            w = frames[0].image.shape[1] if frames[0].image is not None else 640
            h = frames[0].image.shape[0] if frames[0].image is not None else 480
            video_name = f"swing_{ts_tag}{suffix}.mp4"
            kva_path = kva_writer.write(
                annotations, trail_store, ts_tag,
                camera_suffix=suffix, video_filename=video_name,
                frame_width=w, frame_height=h,
            )
            if kva_path:
                log.info("KVA saved: %s", kva_path)

    def _on_playback(self) -> None:
        from .shot_library_dialog import ShotLibraryDialog
        dlg = ShotLibraryDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.selected_csv_path:
            self._start_playback(dlg.selected_csv_path)
            return
        # User clicked "Browse CSV..." or closed — fall back to file dialog
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Recording", get_data_dir(), "CSV Files (*.csv)"
        )
        if path:
            self._start_playback(path)

    def _on_tare(self, settings_dialog: QDialog | None = None) -> None:
        """Start collecting tare samples (step off boards first)."""
        if not self._backend or not self._backend.is_open:
            self._controls.set_status("Connect a board first", "orange")
            return
        if isinstance(self._backend, SimulatorBackend):
            message = "Tare is only available for physical boards."
            # Settings is modal and can cover the main window's status text.
            if settings_dialog is not None:
                QMessageBox.information(settings_dialog, "Tare", message)
            else:
                self._controls.set_status(message, "orange")
            return
        self._auto_tare_pending = False
        self._tare_collecting = True
        self._tare_samples = []
        self._reset_measurements()
        self._controls.set_status("Taring... step off the boards", "#cccc00")

    # ---- Auto-update ----

    def _on_update_check_result(self, manifest: dict | None) -> None:
        """Called from background thread when update check completes."""
        if manifest is None:
            return
        self._update_manifest = manifest
        version = manifest.get("version", "?")
        notes = manifest.get("notes", "")
        text = f"Update available: v{version}"
        if notes:
            text += f" - {notes}"
        text += "  (click to download)"
        # Use QTimer.singleShot to update UI from the main thread
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self._show_update_banner(text))

    def _show_update_banner(self, text: str) -> None:
        self._update_banner.setText(text)
        self._update_banner.show()

    def _on_update_clicked(self) -> None:
        """Download and launch the update."""
        if self._update_manifest is None:
            return
        from ..updater import download_url_for_platform, download_update, launch_installer
        url = download_url_for_platform(self._update_manifest)
        if url is None:
            self._controls.set_status("No update available for this platform", "orange")
            return

        self._update_banner.setText("Downloading update...")
        self._update_banner.setEnabled(False)

        import threading

        def _do_download():
            def _progress(downloaded, total):
                if total > 0:
                    pct = int(100 * downloaded / total)
                    from PySide6.QtCore import QTimer
                    QTimer.singleShot(0, lambda: self._update_banner.setText(
                        f"Downloading update... {pct}%"))

            path = download_update(url, progress_cb=_progress)
            from PySide6.QtCore import QTimer
            if path is not None:
                QTimer.singleShot(0, lambda: self._on_download_complete(path))
            else:
                QTimer.singleShot(0, lambda: self._on_download_failed())

        threading.Thread(target=_do_download, daemon=True, name="update-dl").start()

    def _on_download_complete(self, path) -> None:
        from ..updater import launch_installer
        import sys
        self._update_banner.setText("Update downloaded. Installing...")
        launch_installer(path)
        if sys.platform == "win32":
            # On Windows, quit so the installer can replace files
            self.close()
        else:
            # On Linux, the AppImage was replaced in place
            self._update_banner.setText("Update installed. Restart the app to use the new version.")
            self._update_banner.setEnabled(True)

    def _on_download_failed(self) -> None:
        self._update_banner.setText("Update download failed. Try again later.")
        self._update_banner.setEnabled(True)

    def _on_poweroff_board(self) -> None:
        """Power off the balance board to save batteries."""
        if not self._backend or not self._backend.is_open:
            self._controls.set_status("No board connected", "orange")
            return
        self._backend.shutdown()
        self._backend = None
        self._controls.set_data_state("No live force data (last values retained)")
        self._controls.set_status("Board powered off", "#00cc66")

    def _on_calibrate(self) -> None:
        self._on_details_toggle(True)
        self._stance_calib.start()
        self._weight_bars.set_calibration_instruction(self._stance_calib.instruction)

    def _start_playback(self, path: str) -> None:
        self._in_review = True
        if self._backend and self._backend.is_open:
            self._backend.close()
            self._backend = None

        # Release any previous video reader
        if self._video_reader is not None:
            self._video_reader.release()
            self._video_reader = None

        samples = load_recording(path)
        if not samples:
            self._controls.set_status("Empty recording", "#cc3333")
            return

        self._reset_measurements()
        self._playback = PlaybackController(samples)
        self._playback.start()
        self._viz_tabs.clear_all()
        self._controls.set_data_state("Waiting for replay force data")
        self._controls.set_status(f"Playing: {os.path.basename(path)}", "#cccc00")

        # Check for companion video file(s) — multi-camera aware
        base = path.rsplit(".", 1)[0]
        video_paths: dict[str, str] = {}

        # Single-camera companion
        single = base + ".mp4"
        if os.path.isfile(single):
            video_paths["cam_0"] = single

        # Multi-camera companions: swing_*_cam_0.mp4, swing_*_cam_1.mp4, etc.
        pattern = base + "_cam_*.mp4"
        for vp in sorted(glob.glob(pattern)):
            # Extract camera id from filename
            fname = os.path.basename(vp)
            cam_part = fname.rsplit("_cam_", 1)
            if len(cam_part) == 2:
                cam_id = "cam_" + cam_part[1].replace(".mp4", "")
                video_paths[cam_id] = vp

        if video_paths:
            # Review mode: sync force data to video frame position
            # instead of letting PlaybackController run independently
            self._review_force_samples = samples
            if self._playback is not None:
                self._playback.stop()
                self._playback = None
            frame_timestamps = {}
            try:
                metadata = load_sync_metadata(path)
                if metadata is not None:
                    for cam_id, video_path in video_paths.items():
                        for video in metadata.get("videos", {}).values():
                            if video.get("file") == os.path.basename(video_path):
                                frame_timestamps[cam_id] = video.get("frame_timestamps_monotonic_s", [])
            except (OSError, ValueError, AttributeError, TypeError):
                log.warning("Invalid synchronization metadata; falling back to legacy video timing")
            self._enter_review_from_files(video_paths, frame_timestamps)
        else:
            # Legacy single-video forward playback
            try:
                import cv2
                test_path = base + ".mp4"
                if os.path.isfile(test_path):
                    self._video_reader = cv2.VideoCapture(test_path)
                    if not self._video_reader.isOpened():
                        self._video_reader = None
            except ImportError:
                self._video_reader = None

        if not self._timer.isActive():
            self._timer.start(self.UPDATE_INTERVAL_MS)

    def _tick(self) -> None:
        """Called at ~60 Hz. Drain all available data and update UI."""
        write_sample = None
        entries = []

        if self._playback:
            received = False
            # Like live acquisition, drain the readings due on this tick.
            # A 100 Hz recording must not be replayed at the 60 Hz GUI rate.
            for _ in range(10):
                entry = self._playback.read()
                if entry is None:
                    break
                received = True
                entries.append(entry)
            if not received and self._playback.finished:
                self._controls.set_data_state("Replay ended (last values retained)")
                self._controls.set_status("Playback finished", "gray")
                self._playback = None
                self._in_review = False
                if self._video_reader is not None:
                    self._video_reader.release()
                    self._video_reader = None
                return
            if received and self._video_reader is not None:
                self._show_playback_video_frame()

        elif self._backend and self._backend.is_open:
            if self._recorder:
                write_sample = self._recorder.write
            elif self._cop_preroll is not None:
                write_sample = self._cop_preroll.push
            # Drain all pending readings, keep latest CoP
            for _ in range(10):  # max 10 per tick to avoid blocking
                reading = self._backend.read()
                if reading is None:
                    break

                # Remap sensors for board orientation (portrait mode).
                # SerialBackend handles per-plate remap internally, so
                # only apply the combined remap for single-board backends.
                if not hasattr(self._backend, 'orientation'):
                    reading = remap_for_orientation(reading, self._orientation)

                # Do not let non-finite sensor values contaminate tare or
                # derived metrics, even if a physical tare is in progress.
                if not math.isfinite(reading.total):
                    if self._tare_collecting:
                        self._tare_samples.clear()
                    entries.append(InvalidCoPSample(reading, "non_finite_load"))
                    continue

                # Auto-tare on first readings from a new connection (SHA-36)
                if self._auto_tare_pending and not self._tare_collecting:
                    self._auto_tare_pending = False
                    self._tare_collecting = True
                    self._tare_samples = []
                    log.info("Auto-tare awaiting unloaded board(s)")
                    self._controls.set_status("Step off all boards for tare", "orange")

                # Tare collection: gather 50 samples then compute offsets
                if self._tare_collecting:
                    # Never zero bodyweight: wait for consecutive distinct unloaded
                    # samples, including after a dual-board assignment.
                    if not is_unloaded_for_tare(reading):
                        self._tare_samples.clear()
                        entries.append(InvalidCoPSample(reading, "tare_wait_unloaded"))
                        self._controls.set_status("Step off all boards for tare", "orange")
                        continue
                    if self._tare_samples and reading.timestamp <= self._tare_samples[-1].timestamp:
                        entries.append(InvalidCoPSample(reading, "tare_duplicate"))
                        continue
                    if self._tare_samples and reading.timestamp - self._tare_samples[-1].timestamp > 0.5:
                        self._tare_samples.clear()
                    entries.append(InvalidCoPSample(reading, "tare"))
                    self._tare_samples.append(reading)
                    if len(self._tare_samples) >= 50:
                        self._tare_offsets = TareOffsets.from_readings(
                            self._tare_samples)
                        self._tare_collecting = False
                        self._tare_samples = []
                        self._controls.set_status(
                            "Tare complete", "#00cc66")
                    continue

                # Apply tare offsets if set
                if self._tare_offsets is not None:
                    reading = self._tare_offsets.apply(reading)

                s = self._cop_calc.compute(reading)
                entries.append(s if s is not None else InvalidCoPSample(reading, "cop_unavailable"))

        if isinstance(self._backend, DualWbbBackend):
            self._backend.diagnostics()

        # The force status is independent of recording and connection messages.
        # Retain historical plots, but explicitly label a stale/invalid snapshot.
        now = time.monotonic()
        if entries:
            self._last_force_received = now
            if isinstance(entries[-1], InvalidCoPSample):
                self._controls.set_data_state("Force unavailable (last valid values retained)")
            else:
                self._controls.set_data_state("Replay force data" if self._playback else "Live force data", True)
        elif self._playback is None:
            if not self._backend or not self._backend.is_open:
                self._controls.set_data_state("No live force data (last values retained)")
            elif now - self._last_force_received >= 1.0:
                self._controls.set_data_state("Force data stale (last values retained)")

        # Process each reading in acquisition order; one GUI tick renders
        # only the final valid snapshot and any just-completed swing result.
        sample = None
        compression_result = None
        for entry in entries:
            if isinstance(entry, InvalidCoPSample):
                self._viz_tabs.mark_invalid(entry.timestamp)
                sample = None  # never render a stale earlier valid point after a gap
                self._bw_norm.interrupt()
                self._velocity_calc.reset()
                self._cop_stability.interrupt()
                if write_sample is not None:
                    write_sample(entry)
                continue

            sample = entry
            previous_phase = self._swing_detector.phase
            phase = self._swing_detector.update(sample)
            impact_detected = phase == SwingPhase.IMPACT and previous_phase != phase
            torque_result = self._torque_calc.update(sample)
            velocity = self._velocity_calc.update(sample)
            self._stance_calib.update(sample)
            self._bw_norm.feed(sample.total_kg, eligible=phase == SwingPhase.ADDRESS,
                               timestamp=sample.timestamp)
            sample.force_bw = self._bw_norm.normalize(sample.total_kg)
            self._cop_stability.update(sample.cop_x, sample.cop_y, sample.timestamp)

            completed = self._compression_calc.update(sample, phase, velocity)
            if completed is not None:
                compression_result = completed
            if write_sample is not None:
                write_sample(sample, compression=completed, torque=torque_result,
                             impact_detected=impact_detected)
            self._coach_collector.set_bodyweight(
                self._bw_norm.bodyweight_kg if self._bw_norm.is_calibrated else None
            )
            self._coach_collector.feed(sample, phase, velocity=velocity,
                                       torque=torque_result, compression=completed)

        if sample is None:
            return

        self._viz_tabs.update(sample, phase)
        self._weight_bars.update_data(sample)
        self._weight_bars.set_phase(phase.value)
        self._weight_bars.set_torque(torque_result.torque_nm)

        if velocity:
            self._weight_bars.set_speed(velocity.speed)

        if compression_result:
            self._weight_bars.set_compression(compression_result.peak_force_ratio)
            self._weight_bars.set_compression_angle(compression_result.angle_deg)

        # Assemble flat values dict for key metrics bar
        values: dict[str, object] = {
            "total_kg": sample.total_kg,
            "balance_lr": (sample.pct_left, sample.pct_right),
            "phase": phase.value,
            "pct_left": sample.pct_left,
            "pct_right": sample.pct_right,
            "pct_front": sample.pct_front,
            "pct_back": sample.pct_back,
            "cop_x": sample.cop_x,
            "cop_y": sample.cop_y,
            "left_kg": sample.left_kg,
            "right_kg": sample.right_kg,
            "torque_nm": torque_result.torque_nm,
            # Per-sensor values for OBS heatmap
            "sensor_tl": sample.raw.top_left,
            "sensor_tr": sample.raw.top_right,
            "sensor_bl": sample.raw.bottom_left,
            "sensor_br": sample.raw.bottom_right,
        }
        if velocity:
            values.update(
                cop_speed=velocity.speed,
                velocity_dx=velocity.dx_dt,
                velocity_dy=velocity.dy_dt,
            )
        if compression_result:
            values.update(
                compression=compression_result.peak_force_ratio,
                comp_angle=compression_result.angle_deg,
            )
        if self._bw_norm.is_calibrated:
            values["force_bw"] = sample.force_bw * 100
            values["bodyweight_kg"] = self._bw_norm.bodyweight_kg
        if self._cop_stability.sample_count > 10:
            values["rms_sway"] = self._cop_stability.rms_sway_mm
            values["cop_path_length"] = self._cop_stability.path_length_mm
        if self._stance_calib.stance_width_mm is not None:
            values["stance_width"] = self._stance_calib.stance_width_mm
        values.update(self._last_nova_values)
        values.update(self._last_pose_values)
        self._key_metrics.update_values(values)

        # Push to OBS overlay
        if self._obs is not None:
            self._obs.push(values)

        # Update stance calibration UI
        if self._stance_calib.state not in (CalibrationState.IDLE, CalibrationState.DONE):
            self._weight_bars.set_calibration_instruction(self._stance_calib.instruction)
        elif self._stance_calib.state == CalibrationState.DONE:
            self._weight_bars.set_stance(self._stance_calib.stance_width_mm)
            self._weight_bars.set_calibration_instruction("")

    # ---- Camera lifecycle (multi-camera) ----

    def _pick_camera(self, exclude_indices: set[int] | None = None) -> tuple[int, str, int | None] | None:
        """Show camera picker dialog and return (device_index, label, backend) or None."""
        from .camera_picker_dialog import CameraPickerDialog
        dlg = CameraPickerDialog(self, exclude_indices=exclude_indices)
        if dlg.exec() == QDialog.Accepted:
            return dlg.selected_camera()
        return None

    def _on_camera_toggle(self, start: bool) -> None:
        log.info("Camera toggle: %s", "start" if start else "stop")
        if start:
            if not _CAMERA_AVAILABLE:
                self._controls.set_status(
                    "Camera needs: pip install opencv-python mediapipe", "#cc3333"
                )
                self._camera_active = False
                return
            self._start_camera()
        else:
            self._stop_all_cameras()

    def _start_camera(self) -> None:
        """Show camera picker, then settings dialog, then add the chosen camera."""
        # Collect device indices already in use so enumeration skips them
        exclude = set()
        if self._camera_mgr:
            for slot in self._camera_mgr.slots.values():
                if slot.device_index is not None:
                    exclude.add(slot.device_index)

        try:
            result = self._pick_camera(exclude_indices=exclude)
        except Exception as exc:
            log.error("Camera picker failed: %s", exc, exc_info=True)
            self._controls.set_status(f"Camera error: {exc}", "#cc3333")
            self._camera_active = False
            return
        if result is None:
            self._camera_active = False
            return

        device, label, backend = result

        # Load persisted settings or use defaults
        from .settings_config import get_camera_settings, save_camera_settings
        saved = get_camera_settings(label)
        init_w = saved["width"] if saved else 1280
        init_h = saved["height"] if saved else 720
        init_fps = saved["fps"] if saved else 30.0
        init_rot = saved.get("rotation", 0) if saved else 0

        # Show settings dialog for initial configuration
        dlg = CameraSettingsDialog(init_w, init_h, init_fps, init_rot, parent=self)
        if dlg.exec() != QDialog.Accepted:
            self._camera_active = False
            return
        nw, nh, nfps, nrot = dlg.selected_settings()
        save_camera_settings(label, nw, nh, nfps, nrot)

        if self._camera_mgr is None:
            self._camera_mgr = CameraManager()
            self._camera_mgr.frame_ready.connect(self._on_camera_frame_multi)
            self._camera_mgr.camera_error.connect(self._on_camera_error_multi)
            self._camera_mgr.settings_applied.connect(self._on_settings_applied)
            self._camera_mgr.capture_stats.connect(self._on_capture_stats)

        cam_id = self._camera_mgr.add_camera(
            device, label, width=nw, height=nh, fps=nfps, backend=backend,
            rotation=nrot,
        )
        tab = self._viz_tabs.add_camera_tab(cam_id, label)
        tab.remove_requested.connect(self._on_camera_remove)
        tab.pose_toggle_requested.connect(self._on_camera_pose_toggle)
        tab.settings_requested.connect(self._on_camera_settings)
        tab.calibration_changed.connect(self._on_calibration_changed)
        self._load_spatial_calibration(tab, label)
        self._camera_active = True
        self._controls.set_status(
            f"Camera active: {nw}x{nh} @ {int(nfps)}fps", "#00cc66"
        )

    def _on_add_camera(self) -> None:
        """Handle '+' button click to add another camera."""
        if not _CAMERA_AVAILABLE:
            self._controls.set_status(
                "Camera needs: pip install opencv-python mediapipe", "#cc3333"
            )
            return

        # Collect device indices already in use
        exclude = set()
        if self._camera_mgr:
            for slot in self._camera_mgr.slots.values():
                if slot.device_index is not None:
                    exclude.add(slot.device_index)

        try:
            result = self._pick_camera(exclude_indices=exclude)
        except Exception as exc:
            log.error("Camera picker failed: %s", exc, exc_info=True)
            self._controls.set_status(f"Camera error: {exc}", "#cc3333")
            return
        if result is None:
            return

        device, label, backend = result

        # Load persisted settings or use defaults
        from .settings_config import get_camera_settings, save_camera_settings
        saved = get_camera_settings(label)
        init_w = saved["width"] if saved else 1280
        init_h = saved["height"] if saved else 720
        init_fps = saved["fps"] if saved else 30.0
        init_rot = saved.get("rotation", 0) if saved else 0

        # Show settings dialog for initial configuration
        dlg = CameraSettingsDialog(init_w, init_h, init_fps, init_rot, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        nw, nh, nfps, nrot = dlg.selected_settings()
        save_camera_settings(label, nw, nh, nfps, nrot)

        if self._camera_mgr is None:
            self._camera_mgr = CameraManager()
            self._camera_mgr.frame_ready.connect(self._on_camera_frame_multi)
            self._camera_mgr.camera_error.connect(self._on_camera_error_multi)
            self._camera_mgr.settings_applied.connect(self._on_settings_applied)
            self._camera_mgr.capture_stats.connect(self._on_capture_stats)

        cam_id = self._camera_mgr.add_camera(
            device, label, width=nw, height=nh, fps=nfps, backend=backend,
            rotation=nrot,
        )
        tab = self._viz_tabs.add_camera_tab(cam_id, label)
        tab.remove_requested.connect(self._on_camera_remove)
        tab.pose_toggle_requested.connect(self._on_camera_pose_toggle)
        tab.settings_requested.connect(self._on_camera_settings)
        tab.calibration_changed.connect(self._on_calibration_changed)
        self._load_spatial_calibration(tab, label)
        self._controls.set_status(
            f"{label} added: {nw}x{nh} @ {int(nfps)}fps", "#00cc66"
        )

    def _stop_all_cameras(self) -> None:
        """Stop all cameras and remove all camera tabs."""
        self._camera_active = False
        if self._camera_mgr is not None:
            for cam_id in list(self._camera_mgr.slots):
                self._viz_tabs.remove_camera_tab(cam_id)
            self._camera_mgr.stop_all()
            self._camera_mgr = None
        for rec in self._video_recorders.values():
            rec.stop()
        self._video_recorders.clear()
        self._next_device_index = 0

    def _on_camera_remove(self, camera_id: str) -> None:
        """Handle removal of a single camera."""
        if self._camera_mgr is not None:
            self._camera_mgr.remove_camera(camera_id)
        self._viz_tabs.remove_camera_tab(camera_id)
        rec = self._video_recorders.pop(camera_id, None)
        if rec is not None:
            rec.stop()
        # If no cameras left, reset state
        if self._camera_mgr and not self._camera_mgr.slots:
            self._camera_mgr = None
            self._camera_active = False
            self._next_device_index = 0

    def _on_camera_pose_toggle(self, camera_id: str) -> None:
        """Toggle pose detection for a camera."""
        if self._camera_mgr is not None:
            enabled = self._camera_mgr.toggle_pose(camera_id)
            state = "on" if enabled else "off"
            self._controls.set_status(f"Pose {state} for {camera_id}", "#cccc00")

    def _on_camera_settings(self, camera_id: str) -> None:
        """Open per-camera resolution/fps/rotation settings dialog."""
        if self._camera_mgr is None:
            return
        w, h, fps = self._camera_mgr.get_settings(camera_id)
        slot = self._camera_mgr.slots.get(camera_id)
        cur_rot = slot.rotation if slot is not None else 0
        dlg = CameraSettingsDialog(w, h, fps, cur_rot, parent=self)
        if dlg.exec() == QDialog.Accepted:
            nw, nh, nfps, nrot = dlg.selected_settings()
            self._camera_mgr.update_camera_settings(camera_id, nw, nh, nfps, nrot)
            self._controls.set_status(
                f"{camera_id}: {nw}x{nh} @ {int(nfps)}fps", "#00cc66"
            )
            # Persist settings for next session
            if slot is not None:
                from .settings_config import save_camera_settings
                save_camera_settings(slot.label, nw, nh, nfps, nrot)

    def _on_settings_applied(self, camera_id: str, actual_w: int,
                             actual_h: int, actual_fps: float) -> None:
        """Show feedback when actual camera settings differ from requested."""
        if self._camera_mgr is None:
            return
        slot = self._camera_mgr.slots.get(camera_id)
        if slot is None:
            return
        req_w = slot.width
        req_h = slot.height
        req_fps = slot.fps
        if (req_w is not None and
                (actual_w != req_w or actual_h != req_h
                 or abs(actual_fps - req_fps) > 0.5)):
            self._controls.set_status(
                f"{camera_id}: got {actual_w}x{actual_h} @ {int(actual_fps)}fps"
                f" (requested {req_w}x{req_h} @ {int(req_fps)}fps)",
                "#cccc00",
            )
        else:
            self._controls.set_status(
                f"{camera_id}: {actual_w}x{actual_h} @ {int(actual_fps)}fps",
                "#00cc66",
            )

    def _on_capture_stats(self, camera_id: str, stats) -> None:
        """Route capture health stats to the correct camera tab."""
        self._viz_tabs.update_camera_stats(camera_id, stats)

    def _on_calibration_changed(self, camera_id: str) -> None:
        """Persist spatial calibration when the user sets or clears it."""
        tab = self._viz_tabs.get_camera_tab(camera_id)
        if tab is None or self._camera_mgr is None:
            return
        slot = self._camera_mgr.slots.get(camera_id)
        label = slot.label if slot is not None else camera_id
        from .settings_config import save_spatial_calibration
        cal = tab.spatial_calibration
        if cal is not None:
            save_spatial_calibration(label, cal.to_dict())
            self._controls.set_status(
                f"{camera_id}: spatial calibration set "
                f"({cal.mm_per_pixel:.3f} mm/px)", "#00cc66",
            )
        else:
            save_spatial_calibration(label, {})

    def _load_spatial_calibration(self, tab, label: str) -> None:
        """Restore persisted spatial calibration for a camera tab."""
        from .settings_config import get_spatial_calibration
        from ..camera.spatial_calibration import SpatialCalibration
        data = get_spatial_calibration(label)
        if data and data.get("point_a"):
            try:
                cal = SpatialCalibration.from_dict(data)
                tab.set_spatial_calibration(cal)
            except (KeyError, TypeError, ValueError):
                pass  # corrupted data — ignore

    def _on_camera_frame_multi(self, camera_id: str, pose_frame, result) -> None:
        """Route frame to the correct camera tab."""
        if self._in_review:
            return
        self._viz_tabs.update_camera(camera_id, pose_frame, result)
        # Push to frame buffer if recording
        landmarks = pose_frame.landmarks if hasattr(pose_frame, 'landmarks') else None
        world_lm = pose_frame.world_landmarks if hasattr(pose_frame, 'world_landmarks') else None
        self._viz_tabs.push_frame_to_buffer(
            camera_id, pose_frame.image,
            landmarks=landmarks,
            world_landmarks=world_lm, timestamp=pose_frame.timestamp,
        )
        # Write to video recorder if recording
        rec = self._video_recorders.get(camera_id)
        if rec is not None:
            rec.write(pose_frame.image)
            if self._recorder is not None:
                self._recorder.add_video_frame(camera_id, pose_frame.timestamp)
        # Cache pose values from first camera with valid pose
        if result is not None and getattr(result, "has_landmarks", False):
            self._last_pose_values = {
                "hip_rotation": result.hip_rotation_deg,
                "shoulder_rotation": result.shoulder_rotation_deg,
                "x_factor": result.x_factor_deg,
                "spine_angle": result.spine_angle_deg,
                "com_sway": result.com_sway_mm,
                "torso_forward_bend": result.torso_forward_bend_deg,
                "torso_side_bend": result.torso_side_bend_deg,
                "pelvis_forward_bend": result.pelvis_forward_bend_deg,
                "pelvis_side_bend": result.pelvis_side_bend_deg,
                "left_knee_flex": result.left_knee_flex_deg,
                "right_knee_flex": result.right_knee_flex_deg,
                "hip_hinge": result.hip_hinge_deg,
                "left_arm_torso": result.left_arm_torso_angle_deg,
                "right_arm_torso": result.right_arm_torso_angle_deg,
                "spine_vs_vertical": result.spine_angle_vs_vertical_deg,
            }
            # Serialize landmarks for OBS skeleton overlay
            if landmarks is not None:
                self._last_pose_values["_landmarks"] = [
                    [lm.x, lm.y, lm.visibility] for lm in landmarks
                ]
            # Feed pose data to Swing Coach (captures per-phase snapshots)
            self._coach_collector.feed_pose(
                self._swing_detector.phase,
                result=result,
            )

    def _on_camera_error_multi(self, camera_id: str, msg: str) -> None:
        log.error("Camera error [%s]: %s", camera_id, msg)
        self._controls.set_status(f"{camera_id}: {msg}", "#cc3333")
        self._viz_tabs.remove_camera_tab(camera_id)
        if self._camera_mgr and not self._camera_mgr.slots:
            self._camera_mgr = None
            self._camera_active = False
            self._next_device_index = 0

    # ---- Review mode ----

    def _enter_review_from_buffers(self, buffers: dict) -> None:
        """Enter review mode using in-memory frame buffers."""
        self._in_review = True
        self._review_ctrl = ReviewController(self)
        self._review_ctrl.load_from_buffers(buffers)
        # enter_review creates dual view if needed (even for single camera)
        self._viz_tabs.enter_review(self._review_ctrl.total_frames)
        # Wire AFTER enter_review so the dual view / transport bar exist
        self._wire_review_controller()
        self._controls.set_review_mode(True)

    def _enter_review_from_files(self, video_paths: dict[str, str],
                                 frame_timestamps: dict[str, list[float]] | None = None) -> None:
        """Enter review mode using MP4 video files."""
        self._in_review = True
        # Create temporary camera tabs for any missing cameras
        for cam_id in video_paths:
            if self._viz_tabs.get_camera_tab(cam_id) is None:
                tab = self._viz_tabs.add_camera_tab(cam_id, cam_id)
                tab.remove_requested.connect(self._on_camera_remove)

        self._review_ctrl = ReviewController(self)
        self._review_ctrl.load_from_files(video_paths, frame_timestamps=frame_timestamps)
        # enter_review creates dual view if needed
        self._viz_tabs.enter_review(self._review_ctrl.total_frames)
        # Wire AFTER enter_review so the dual view / transport bar exist
        self._wire_review_controller()
        self._controls.set_review_mode(True)

    def _wire_review_controller(self) -> None:
        """Connect ReviewController signals to UI."""
        ctrl = self._review_ctrl
        if ctrl is None:
            return
        ctrl.frame_changed.connect(self._on_review_frame)
        ctrl.position_changed.connect(self._on_review_position)
        ctrl.playback_finished.connect(self._on_review_finished)

        # Wire transport bar — recording view takes priority over camera panel
        rv = self._viz_tabs.recording_view
        cp = self._viz_tabs.camera_panel
        tb = None
        if rv is not None:
            tb = rv.transport
        else:
            tb = cp.transport
        if tb is not None:
            tb.play_pause_clicked.connect(ctrl.toggle_play_pause)
            tb.step_forward_clicked.connect(ctrl.step_forward)
            tb.step_backward_clicked.connect(ctrl.step_backward)
            tb.seek_requested.connect(ctrl.seek)
            tb.speed_changed.connect(ctrl.set_speed)
            tb.exit_review_clicked.connect(self._exit_review)

    def _on_review_frame(self, frames: list) -> None:
        """Route review frames to their camera tabs."""
        for rf in frames:
            self._viz_tabs.show_review_frame(rf.camera_id, rf.image, rf.landmarks)

    def _on_review_position(self, current: int, total: int) -> None:
        """Update transport bar position and sync force data to video frame."""
        rv = self._viz_tabs.recording_view
        cp = self._viz_tabs.camera_panel
        tb = rv.transport if rv is not None else cp.transport
        if tb is not None:
            fps = self._review_ctrl.fps if self._review_ctrl else 30.0
            tb.set_position(current, total, fps)
            tb.set_playing(
                self._review_ctrl.is_playing if self._review_ctrl else False
            )

        # Sync force data visualization to the current video frame
        sample = self._force_sample_for_frame(current, total)
        if sample is not None:
            # Preserve capture time: visual gaps and backwards seeks are meaningful.
            sample = CoPSample(
                cop_x=sample.cop_x, cop_y=sample.cop_y,
                total_kg=sample.total_kg,
                pct_left=sample.pct_left, pct_right=sample.pct_right,
                pct_front=sample.pct_front, pct_back=sample.pct_back,
                timestamp=sample.timestamp,
                raw=sample.raw,
                left_kg=sample.left_kg, right_kg=sample.right_kg,
                left_pct_front=sample.left_pct_front,
                left_pct_back=sample.left_pct_back,
                right_pct_front=sample.right_pct_front,
                right_pct_back=sample.right_pct_back,
                force_bw=sample.force_bw,
            )
            phase = SwingPhase.IDLE
            self._viz_tabs.update(sample, phase)
            self._weight_bars.update_data(sample)
        else:
            target = self._review_ctrl.current_timestamp if self._review_ctrl else None
            if target is not None:
                self._viz_tabs.mark_invalid(target)
            else:
                self._viz_tabs.clear_all()

    def _force_sample_for_frame(self, frame_index: int, total_frames: int):
        """Map a video frame index to the corresponding force data sample."""
        samples = self._review_force_samples
        if not samples or total_frames <= 0:
            return None
        target = self._review_ctrl.current_timestamp if self._review_ctrl else None
        if target is None:
            # Legacy recordings have no frame time references. Interpolate
            # elapsed recording time rather than assuming uniform row spacing.
            frac = frame_index / max(total_frames - 1, 1)
            target = samples[0].timestamp + frac * (samples[-1].timestamp - samples[0].timestamp)
        elif not samples[0].timestamp <= target <= samples[-1].timestamp:
            return None
        pos = bisect_left(samples, target, key=lambda entry: entry.timestamp)
        candidates = (max(0, pos - 1), min(pos, len(samples) - 1))
        idx = min(candidates, key=lambda i: abs(samples[i].timestamp - target))
        sample = samples[idx]
        return sample if isinstance(sample, CoPSample) else None

    def _on_review_finished(self) -> None:
        """Playback reached end."""
        rv = self._viz_tabs.recording_view
        cp = self._viz_tabs.camera_panel
        tb = rv.transport if rv is not None else cp.transport
        if tb is not None:
            tb.set_playing(False)

    def _exit_review(self) -> None:
        """Leave review mode. If in recording studio, stay and re-arm for next shot."""
        self._in_review = False
        if self._review_ctrl is not None:
            self._review_ctrl.release()
            self._review_ctrl = None
        self._review_force_samples = None
        self._viz_tabs.exit_review()
        self._controls.set_review_mode(False)

        if self._viz_tabs.is_recording_mode:
            # Stay in the studio — re-arm pre-roll for the next shot
            self._start_preroll()
            rv = self._viz_tabs.recording_view
            if rv is not None and self._nova_connected:
                rv.set_auto_armed(True)
            self._controls.set_status("Recording studio — preview", "#cccc00")
            return

        self._controls.set_recording(False)
        self._controls.set_status("Live", "#00cc66")

    # ---- Keyboard shortcuts ----

    def keyPressEvent(self, event) -> None:
        key = event.key()
        # Escape exits recording mode even outside review
        if key == Qt.Key_Escape and self._viz_tabs.is_recording_mode:
            self._exit_review()
            return
        if self._review_ctrl is not None:
            if key == Qt.Key_Space:
                self._review_ctrl.toggle_play_pause()
                rv = self._viz_tabs.recording_view
                cp = self._viz_tabs.camera_panel
                tb = rv.transport if rv is not None else cp.transport
                if tb is not None:
                    tb.set_playing(self._review_ctrl.is_playing)
                return
            elif key == Qt.Key_Left:
                self._review_ctrl.step_backward()
                return
            elif key == Qt.Key_Right:
                self._review_ctrl.step_forward()
                return
            elif key == Qt.Key_Escape:
                self._exit_review()
                return
        super().keyPressEvent(event)

    # ---- Nova lifecycle ----

    def _on_nova_toggle(self, start: bool) -> None:
        if start:
            if not _NOVA_AVAILABLE:
                self._controls.set_status(
                    "Nova needs: pip install zeroconf", "#cc3333"
                )
                self._nova_active = False
                return
            self._start_nova()
        else:
            self._stop_nova()

    def _start_nova(self) -> None:
        self._nova_active = True
        self._nova_thread = NovaConnectionThread()
        self._nova_thread.shot_received.connect(self._on_nova_shot)
        self._nova_thread.connection_changed.connect(self._on_nova_connection)
        self._nova_thread.error.connect(self._on_nova_error)
        self._nova_thread.status_message.connect(self._on_nova_status)
        self._nova_thread.start()
        # Start UDP trigger listener
        self._udp_trigger = NovaUDPTriggerThread()
        self._udp_trigger.trigger_timestamped.connect(self._on_udp_trigger)
        self._udp_trigger.error.connect(self._on_udp_trigger_error)
        self._udp_trigger.start()
        self._controls.set_status("Nova starting...", "#cccc00")

    def _stop_nova(self) -> None:
        self._nova_active = False
        if self._udp_trigger is not None:
            self._udp_trigger.stop()
            self._udp_trigger = None
        if self._nova_thread is not None:
            self._nova_thread.stop()
            self._nova_thread = None
        self._nova_connected = False
        self._viz_tabs.set_nova_connection(False, "Launch monitor inactive")
        self._controls.set_status("Nova stopped", "gray")

    # ---- Audio trigger lifecycle ----

    def _on_audio_toggle(self, start: bool) -> None:
        if start:
            if not _AUDIO_AVAILABLE:
                self._controls.set_status(
                    "Audio trigger needs: pip install sounddevice", "#cc3333"
                )
                self._audio_trigger_active = False
                return
            self._start_audio_trigger()
        else:
            self._stop_audio_trigger()

    def _start_audio_trigger(self) -> None:
        self._audio_trigger_active = True
        cfg = AudioTriggerConfig(
            threshold=self._settings.get("audio_threshold", 0.25),
            cooldown_s=self._settings.get("audio_cooldown", 2.0),
        )
        self._audio_trigger = AudioTriggerThread(config=cfg)
        self._audio_trigger.trigger_timestamped.connect(self._on_audio_trigger)
        self._audio_trigger.error.connect(self._on_audio_trigger_error)
        self._audio_trigger.start()
        # Ensure pre-roll is active so the trigger has data to capture
        if self._cop_preroll is None:
            self._start_preroll()
        self._controls.set_status("Audio trigger armed", "#cccc00")

    def _stop_audio_trigger(self) -> None:
        self._audio_trigger_active = False
        if self._audio_trigger is not None:
            self._audio_trigger.stop()
            self._audio_trigger = None
        self._controls.set_status("Audio trigger stopped", "gray")

    def _on_audio_trigger_error(self, msg: str) -> None:
        self._controls.set_status(f"Audio trigger: {msg}", "#cc3333")

    # ---- Replay folder observer (SHA-26) ----

    def _on_auto_replay_toggle(self, enabled: bool) -> None:
        from .settings_config import save_settings
        self._settings["auto_replay"] = enabled
        save_settings(self._settings)
        if enabled:
            self._start_folder_observer()
        else:
            self._stop_folder_observer()

    def _start_folder_observer(self) -> None:
        if self._folder_observer is not None and self._folder_observer.active:
            return
        self._folder_observer = ReplayFolderObserver(get_data_dir(), parent=self)
        self._folder_observer.new_recording.connect(self._on_new_recording)
        self._folder_observer.start()
        self._controls.set_status("Auto-replay active", "#cccc00")

    def _stop_folder_observer(self) -> None:
        if self._folder_observer is not None:
            self._folder_observer.stop()
            self._folder_observer = None
        self._controls.set_status("Auto-replay stopped", "gray")

    def _on_new_recording(self, path: str) -> None:
        """Auto-play a newly detected recording if the app is idle."""
        if self._recorder is not None:
            return  # still recording
        if self._playback is not None:
            return  # already playing back
        if self._in_review:
            return  # in review mode
        if self._auto_capture_active:
            return  # auto-capture in progress
        self._start_playback(path)

    def _on_details_toggle(self, show: bool) -> None:
        self._details_drawer.setVisible(show)
        self._controls.set_details_visible(show)

    def _on_coach_analysis(self, analysis) -> None:
        """Handle completed swing analysis from the coach."""
        self._viz_tabs.coach_panel.update_analysis(analysis)
        summary = self._coach_analyzer.session.summarize()
        self._viz_tabs.coach_panel.update_session(summary)
        # Update narrative if it arrives later
        if analysis.llm_narrative:
            self._viz_tabs.coach_panel.update_narrative(analysis.llm_narrative)

    def _on_coach_settings(self) -> None:
        from .coach_settings_dialog import CoachSettingsDialog
        dlg = CoachSettingsDialog(
            self._coach_analyzer, self._profile_store, parent=self,
        )
        dlg.profile_changed.connect(self._on_profile_changed)
        dlg.exec()

    def _on_add_player(self) -> None:
        """Quick-add a new player profile from the coach panel '+' button."""
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "New Player Profile", "Player name:")
        if not ok or not name.strip():
            return
        profile = self._profile_store.add(name.strip())
        self._apply_profile(profile)
        self._refresh_profile_ui()

    def _on_profile_changed(self, profile) -> None:
        """Called when a profile is created, edited, or deleted in the dialog."""
        self._apply_profile(profile)
        self._refresh_profile_ui()

    def _on_profile_switched(self, profile_id: str) -> None:
        """Called when the user picks a different profile from the coach panel dropdown."""
        profile = self._profile_store.set_active(profile_id)
        if profile:
            self._apply_profile(profile)
            self._refresh_profile_ui()

    def _reset_measurements(self) -> None:
        self._swing_detector.reset()
        self._velocity_calc.reset()
        self._compression_calc.reset()
        self._torque_calc.reset()
        self._cop_stability.reset()
        self._stance_calib.reset()
        self._reset_bodyweight()

    def _reset_bodyweight(self) -> None:
        """Clear the previous golfer or connection's normalization reference."""
        self._bw_norm.reset()
        self._coach_collector.set_bodyweight(None)
        if isinstance(self._backend, SimulatorBackend) and self._backend.is_open:
            # The simulator's reference load is known; its cycling swing
            # does not contain a full second of quiet address.
            self._bw_norm.calibrate(self._backend.bodyweight_kg)

    def _apply_profile(self, profile) -> None:
        """Push profile settings into the analyzer and collector."""
        if self._bw_profile_id != profile.id:
            self._bw_profile_id = profile.id
            self._reset_measurements()
        self._coach_analyzer.gender = profile.gender
        self._coach_analyzer.handicap = profile.handicap
        self._coach_collector.active_club = profile.active_club
        self._coach_analyzer.reset_session()

    def _refresh_profile_ui(self) -> None:
        """Sync the profile dropdowns (controls bar + coach panel) with the store."""
        profiles = self._profile_store.profiles
        active = self._profile_store.active
        self._controls.set_profiles(profiles, active.id)
        self._viz_tabs.coach_panel.set_profiles(profiles, active.id)
        self._viz_tabs.coach_panel.set_active_profile(
            active.name, active.gender, active.handicap, active.active_club,
        )

    def _on_settings(self) -> None:
        """Open the settings dialog."""
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(
            camera_active=self._camera_active,
            nova_active=self._nova_active,
            audio_active=self._audio_trigger_active,
            auto_replay=self._folder_observer is not None and self._folder_observer.active,
            current_orientation=self._orientation.value,
            show_benchmarks=self._settings.get("show_benchmarks", False),
            benchmark_gender=self._settings.get("benchmark_gender", "male"),
            benchmark_handicap=self._settings.get("benchmark_handicap", 15),
            parent=self,
        )
        dlg.connect_requested.connect(self._on_connect)
        dlg.tare_requested.connect(lambda: self._on_tare(dlg))
        dlg.pair_requested.connect(self._on_pair)
        dlg.poweroff_requested.connect(self._on_poweroff_board)
        dlg.camera_toggled.connect(self._on_camera_toggle)
        dlg.nova_toggled.connect(self._on_nova_toggle)
        dlg.audio_toggled.connect(self._on_audio_toggle)
        dlg.obs_requested.connect(self._on_obs_settings)
        dlg.orientation_changed.connect(self._on_orientation_changed)
        dlg.benchmarks_changed.connect(self._on_benchmarks_changed)
        dlg.auto_replay_toggled.connect(self._on_auto_replay_toggle)
        dlg.exec()

    def _on_orientation_changed(self, value: str) -> None:
        """Handle board orientation change from settings dialog."""
        from .settings_config import save_settings
        self._orientation = BoardOrientation(value)
        self._settings["board_orientation"] = value
        save_settings(self._settings)
        w, l = get_board_dimensions(self._orientation)
        self._cop_calc = CoPCalculator(board_width=w, board_length=l)
        self._torque_calc = TorqueCalculator(board_width=w, board_length=l)
        # Push orientation to serial backend (per-plate remap)
        if self._backend and hasattr(self._backend, 'orientation'):
            self._backend.orientation = self._orientation
        self._controls.set_status(
            f"Board orientation: {value}", "#00cc66")

    def _on_benchmarks_changed(self, visible: bool, gender: str, handicap: int) -> None:
        """Handle benchmark toggle from settings dialog."""
        from .settings_config import save_settings
        self._settings["show_benchmarks"] = visible
        self._settings["benchmark_gender"] = gender
        self._settings["benchmark_handicap"] = handicap
        save_settings(self._settings)
        self._apply_benchmarks(visible, gender, handicap)

    def _apply_benchmarks(self, visible: bool, gender: str, handicap: int) -> None:
        """Apply benchmark ranges to graph widgets."""
        from ..coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        label, fp = store.get_force_plate_benchmark(gender, handicap if handicap >= 0 else None)
        # Pressure distribution widget: L/R weight bands
        if fp is not None and visible:
            impact = fp.pct_left_at_impact
            backswing = fp.peak_pct_right_backswing
            if impact is not None:
                impact_lo = impact.mean - impact.std
                impact_hi = impact.mean + impact.std
            else:
                impact_lo, impact_hi = 72, 84
            if backswing is not None:
                bs_lo = backswing.mean - backswing.std
                bs_hi = backswing.mean + backswing.std
            else:
                bs_lo, bs_hi = 57, 67
            self._viz_tabs._pressure_dist.set_benchmark_ranges(
                impact_lo, impact_hi, bs_lo, bs_hi, label)
        self._viz_tabs._pressure_dist.set_benchmarks_visible(visible)

    def _on_obs_settings(self) -> None:
        if not _OBS_AVAILABLE:
            from PySide6.QtWidgets import QMessageBox
            detail = _OBS_IMPORT_ERROR or "unknown"
            QMessageBox.warning(
                self,
                "OBS Overlay Unavailable",
                "The OBS browser-source overlay requires the 'websockets' "
                "package, which is not installed.\n\n"
                "Install it with:\n"
                "    pip install 'websockets>=13.0'\n\n"
                "Then restart the application.\n\n"
                f"Import error: {detail}",
            )
            return
        if self._obs is None:
            self._obs = OBSOverlayServer()
        from .obs_settings_dialog import OBSSettingsDialog
        dlg = OBSSettingsDialog(self._obs, parent=self)
        dlg.exec()

    def _on_nova_shot(self, shot) -> None:
        tag = self._recorder.timestamp_tag if self._recorder else None
        self._viz_tabs.add_nova_shot(shot, recording_tag=tag)
        self._weight_bars.set_last_shot(shot)
        # Cache Nova values for the key metrics bar
        ball = shot.ball
        club = shot.club
        self._last_nova_values = {
            "ball_speed": ball.speed,
            "ball_spin": ball.total_spin,
            "ball_back_spin": ball.back_spin,
            "ball_side_spin": ball.side_spin,
            "ball_spin_axis": ball.spin_axis,
            "ball_hla": ball.hla,
            "ball_vla": ball.vla,
            "club_speed": club.speed,
            "club_path": club.path,
            "club_face": club.face_to_target,
            "club_aoa": club.angle_of_attack,
            "club_loft": club.loft,
            "club_lie": club.lie,
            "smash_factor": club.smash_factor,
        }
        # Feed to Swing Coach
        self._coach_collector.feed_nova(self._last_nova_values)
        # Lazy-init shot recorder if recording is active
        if self._recorder and self._shot_recorder is None and _NOVA_AVAILABLE:
            tag = self._recorder.timestamp_tag
            if tag:
                self._shot_recorder = ShotRecorder(get_data_dir())
                self._shot_recorder.start(tag)
        if self._recorder:
            self._recorder.add_event("launch_monitor_shot", "nova_tcp_receipt",
                                     shot.timestamp, f"{shot.device_id}:{shot.shot_number}")
        if self._shot_recorder:
            self._shot_recorder.write(shot)

    def _on_nova_connection(self, connected: bool) -> None:
        self._nova_connected = connected
        text = "Nova connected" if connected else "Nova disconnected"
        self._viz_tabs.set_nova_connection(connected, text)
        if connected:
            self._controls.set_status("Nova connected", "#00cc66")
            # Start pre-roll so auto-trigger works from any mode
            if self._cop_preroll is None:
                self._start_preroll()
        # Update auto-armed indicator in recording studio
        rv = self._viz_tabs.recording_view
        if rv is not None and not self._auto_capture_active:
            rv.set_auto_armed(connected and self._recorder is None)

    def _on_nova_error(self, msg: str) -> None:
        log.error("Nova error: %s", msg)
        self._controls.set_status(f"Nova: {msg}", "#cc3333")
        self._nova_active = False
        self._nova_thread = None

    def _on_nova_status(self, msg: str) -> None:
        self._controls.set_status(msg, "#cccc00")
        self._viz_tabs.set_nova_connection(False, msg)

    def _on_udp_trigger_error(self, msg: str) -> None:
        self._controls.set_status(f"UDP trigger: {msg}", "#cc3333")

    # ---- Auto-trigger (Nova UDP / Audio) ----

    def _start_preroll(self) -> None:
        """Start both CoP and camera pre-roll buffers."""
        # Keep roughly three seconds regardless of the acquisition rate.
        self._cop_preroll = CoPPreRollBuffer(capacity=1000, duration_s=3.0)
        self._viz_tabs.start_preroll_buffering()

    def _stop_preroll(self) -> None:
        """Stop and discard all pre-roll buffers."""
        self._cop_preroll = None
        self._viz_tabs.stop_preroll_buffering()

    def _on_udp_trigger(self, timestamp: float) -> None:
        """Nova UDP receipt time, which can lag the physical strike."""
        self._on_auto_trigger("nova_udp_receipt", timestamp)

    def _on_audio_trigger(self, timestamp: float) -> None:
        """Audio block detection time; includes input and block latency."""
        self._on_auto_trigger("audio_threshold", timestamp)

    def _on_auto_trigger(self, source: str, timestamp: float) -> None:
        """Shared auto-trigger handler for any trigger source (Nova UDP, audio)."""
        # A trigger during manual or automatic recording is still useful metadata.
        if self._recorder is not None:
            self._recorder.add_event("trigger", source, timestamp)
            return
        if self._review_ctrl is not None:
            return
        if self._auto_capture_active:
            return

        self._auto_capture_active = True

        # 1. Snapshot and flush CoP pre-roll
        cop_preroll = self._cop_preroll.flush() if self._cop_preroll else []

        # 2. Snapshot camera frame pre-roll
        frame_preroll = self._viz_tabs.snapshot_preroll()

        try:
            self._begin_capture("auto", cop_preroll, frame_preroll)
        except Exception as exc:
            log.exception("Could not start automatic capture")
            self._finish_capture()
            self._controls.set_status(f"Recording failed: {exc}", "#cc3333")
            return
        self._recorder.add_event("trigger", source, timestamp)
        if self._recorder.timestamp_tag:
            self._viz_tabs.tag_last_nova_shot(self._recorder.timestamp_tag)

        # 6. Update UI
        rv = self._viz_tabs.recording_view
        if rv is not None:
            rv.set_recording_state(True)
            rv.set_auto_capture_state(True)
        self._controls.set_status("Auto-capture...", "#ff9933")

        # 7. Start 1500 ms single-shot timer to auto-stop
        self._auto_capture_timer = QTimer(self)
        self._auto_capture_timer.setSingleShot(True)
        self._auto_capture_timer.timeout.connect(self._on_auto_capture_complete)
        self._auto_capture_timer.start(1500)

    def _on_auto_capture_complete(self) -> None:
        """Auto-capture timer fired — stop recording and enter review."""
        self._auto_capture_active = False
        if self._auto_capture_timer is not None:
            self._auto_capture_timer.stop()
            self._auto_capture_timer = None
        rv = self._viz_tabs.recording_view
        if rv is not None:
            rv.set_auto_capture_state(False)

        if self._viz_tabs.is_recording_mode:
            # In recording studio — full stop with review
            self._on_stop_record()
        else:
            # On normal dashboard — just save and re-arm
            self._on_stop_record_quiet()

    def _on_stop_record_quiet(self) -> None:
        """Save recording without entering review mode (dashboard auto-trigger)."""
        if self._recorder:
            path, ts_tag, vid_count, shots_path = self._finish_capture()
            # Save Kinovea exports before discarding buffers
            buffers = self._viz_tabs.stop_frame_buffering()
            self._save_kinovea_exports(buffers, ts_tag)

            msg = f"Saved: {path}"
            if vid_count:
                msg += f" + {vid_count} video(s)"
            if shots_path:
                msg += " + shots"
            self._controls.set_status(msg, "#cccc00")

        # Re-arm pre-roll for the next shot
        self._start_preroll()

    def _show_playback_video_frame(self) -> None:
        """Read and display the next frame from the companion video."""
        if self._video_reader is None:
            return
        ok, frame = self._video_reader.read()
        if ok:
            self._viz_tabs.show_playback_video_frame(frame)

    def closeEvent(self, event) -> None:
        self._timer.stop()
        # Stop folder observer
        if self._folder_observer is not None:
            self._folder_observer.stop()
            self._folder_observer = None
        # Save dock layout (only when not in recording mode, since docks are hidden)
        if not self._viz_tabs.is_recording_mode:
            self._viz_tabs.save_layout()
        if self._review_ctrl is not None:
            self._review_ctrl.release()
            self._review_ctrl = None
        self._review_force_samples = None
        if self._viz_tabs.is_recording_mode:
            self._viz_tabs.exit_recording_mode()
        if self._camera_mgr is not None:
            self._camera_mgr.stop_all()
            self._camera_mgr = None
        if self._video_reader is not None:
            self._video_reader.release()
            self._video_reader = None
        if self._udp_trigger is not None:
            self._udp_trigger.stop()
            self._udp_trigger = None
        if self._audio_trigger is not None:
            self._audio_trigger.stop()
            self._audio_trigger = None
        if self._nova_thread is not None:
            self._nova_thread.stop()
            self._nova_thread = None
        self._finish_capture()
        if self._backend and self._backend.is_open:
            self._backend.close()
        if self._obs is not None:
            self._obs.stop()
            self._obs = None
        super().closeEvent(event)
