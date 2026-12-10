"""End-to-end regression coverage with actual Qt widgets and simulated inputs."""

import csv
import os
from collections import deque

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
from wbb_golf.board.base import BoardBackend, SensorReading
from wbb_golf.board.simulator import SimulatorBackend
from wbb_golf.coach import llm_coach
from wbb_golf.coach.profiles import PlayerProfile, ProfileStore
from wbb_golf.launch_monitor.trackman_association import build_report
from wbb_golf.processing.cop import CoPCalculator, InvalidCoPSample
from wbb_golf.recording.loader import load_recording
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.recording.synchronization import load_sync_metadata
from wbb_golf.ui import dashboard_container, main_window, settings_config
from wbb_golf.updater import UpdateChecker


@pytest.fixture
def qt_app():
    app = QApplication.instance() or QApplication([])
    return app


@pytest.fixture
def make_window(qt_app, monkeypatch, tmp_path):
    # Isolate persisted settings and external integrations; use real widgets,
    # analysis, timer callbacks, CSV capture, and playback.
    settings = settings_config.AppSettings(first_launch_done=True).model_dump()
    monkeypatch.setattr(settings_config, "load_settings", lambda: settings)
    monkeypatch.setattr(ProfileStore, "_load", lambda self: self._profiles.append(PlayerProfile()))
    monkeypatch.setattr(main_window, "_OBS_AVAILABLE", False)
    monkeypatch.setattr(UpdateChecker, "check_async", lambda *args: None)
    monkeypatch.setattr(llm_coach, "_load_config", lambda: {})
    monkeypatch.setattr(dashboard_container, "load_dashboard_layout", lambda: None)
    monkeypatch.setattr(dashboard_container, "load_visual_choices", lambda: {})
    monkeypatch.setattr(dashboard_container, "save_visual_choices", lambda *args: None)
    monkeypatch.setattr(dashboard_container, "save_dashboard_layout", lambda *args: None)
    monkeypatch.setattr(main_window, "SwingRecorder", lambda: SwingRecorder(str(tmp_path)))
    windows = []

    def create(backend=None):
        window = main_window.MainWindow(backend=backend)
        window._timer.stop()
        windows.append(window)
        return window

    yield create
    QThreadPool.globalInstance().waitForDone(5000)
    for window in windows:
        window.close()
        window.deleteLater()
    qt_app.processEvents()


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("wbb_golf.board.simulator.time.monotonic", lambda: now[0])
    return now


def test_simulator_tare_is_visible_in_real_settings_dialog(make_window, qt_app, monkeypatch):
    window = make_window(SimulatorBackend())
    messages = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda parent, title, message: messages.append(message))

    def click_tare():
        settings = qt_app.activeModalWidget()
        if settings is not None:
            try:
                if settings.windowTitle() == "Settings":
                    settings._tare_btn.click()
            finally:
                settings.accept()

    QTimer.singleShot(0, click_tare)
    window._controls._settings_btn.click()
    assert messages == ["Tare is only available for physical boards."]
    assert not window._tare_collecting
    assert window._bw_norm.bodyweight_kg == 80


def test_simulator_recording_replay_and_offline_association(make_window, clock, tmp_path):
    window = make_window(SimulatorBackend(100, "driver"))
    assert window._bw_norm.bodyweight_kg == 100
    assert not window._auto_tare_pending

    window._on_record()
    window._on_start_recording()
    recorder = window._recorder
    for index in range(1, 565):
        clock[0] = 100 + 0.016 * index
        window._tick()
    window._on_stop_record()
    recording_path = recorder.stop()

    metadata = load_sync_metadata(recording_path)
    with open(recording_path, newline="") as source:
        rows = list(csv.DictReader(source))
    timestamps = [float(row["timestamp"]) for row in rows]
    assert len(rows) == metadata["sample_count"] == metadata["valid_sample_count"]
    assert len(rows) >= 900
    assert [b-a for a, b in zip(timestamps, timestamps[1:])] == pytest.approx([0.01] * (len(rows)-1))
    assert min(float(row["total_kg"]) for row in rows) == 80.0
    assert max(float(row["total_kg"]) for row in rows) == 165.0
    assert all(row["cop_valid"] == "1" for row in rows)
    assert len([row for row in rows if row["compression_ratio"]]) >= 2
    impacts = [event for event in metadata["events"] if event["kind"] == "impact"]
    assert len(impacts) >= 2
    assert all(event["source"] == "pressure_phase_estimate" for event in impacts)

    shots = tmp_path / "synthetic_shots.csv"
    with shots.open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["shot_id", "shot_utc", "ball_speed_mph"])
        writer.writerows((f"test-{i}", event["utc"], "145") for i, event in enumerate(impacts))
    report = build_report(shots, tmp_path, tolerance_seconds=0.02)
    assert report["counts"] == {"matched": len(impacts), "ambiguous": 0, "unmatched": 0}

    window._start_playback(recording_path)
    window._timer.stop()
    playback = window._playback
    origin = clock[0]
    duration = timestamps[-1] - timestamps[0]
    for index in range(int((duration + 0.1) / 0.016) + 1):
        clock[0] = origin + index * 0.016
        window._tick()
    assert playback.finished
    assert window._playback is None


class QueueBoard(BoardBackend):
    """Scripted stand-in for one physical board, with no hardware access."""

    def __init__(self):
        self.readings = deque()
        self.running = False

    def open(self):
        self.running = True

    def close(self):
        self.running = False

    @property
    def is_open(self):
        return self.running

    def read(self):
        return self.readings.popleft() if self.readings else None


def test_physical_like_tare_quiet_calibration_and_invalid_rows(make_window, clock):
    backend = QueueBoard()
    window = make_window(backend)
    window._on_record()
    window._on_start_recording()
    recorder = window._recorder

    def feed(load, count):
        for _ in range(count):
            clock[0] += 0.016
            backend.readings.append(SensorReading(load, load, load, load, clock[0]))
            window._tick()

    feed(0.5, 50)
    assert not window._tare_collecting
    assert window._tare_offsets.top_left == pytest.approx(0.5)
    assert not window._bw_norm.is_calibrated
    feed(25.5, 59)
    feed(0.5, 1)
    feed(25.5, 63)
    assert not window._bw_norm.is_calibrated
    feed(25.5, 1)
    assert window._bw_norm.bodyweight_kg == pytest.approx(100.0)
    assert window._cop_calc.noise_floor_kg == CoPCalculator.DEFAULT_NOISE_FLOOR

    window._on_tare()
    assert not window._bw_norm.is_calibrated
    assert window._tare_collecting
    feed(0.5, 50)
    window._on_stop_record()
    readings = load_recording(recorder.stop())
    reasons = [sample.reason for sample in readings if isinstance(sample, InvalidCoPSample)]
    assert len(readings) == 50 + 59 + 1 + 64 + 50
    assert reasons.count("tare") == 100
    assert reasons.count("cop_unavailable") == 1


def test_real_video_review_uses_capture_time_and_valid_force_rows(make_window, tmp_path):
    cv2 = pytest.importorskip("cv2")
    import numpy as np
    from wbb_golf.camera.video_recorder import VideoRecorder

    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start()
    calc = CoPCalculator()
    for timestamp, load in ((10.0, 20), (10.04, 0), (10.10, 25), (10.16, 30)):
        raw = SensorReading(load, load, load, load, timestamp)
        sample = calc.compute(raw)
        recorder.write(sample if sample is not None else InvalidCoPSample(raw, "cop_unavailable"))

    for camera_id, stamps in {"cam_0": [10.0, 10.04, 10.10, 10.16],
                              "cam_1": [10.01, 10.10, 10.15]}.items():
        video = VideoRecorder(str(tmp_path), fps=25.0)
        video_path = video.start(recorder.timestamp_tag + "_" + camera_id)
        recorder.register_video(camera_id, video_path)
        for index, timestamp in enumerate(stamps):
            video.write(np.full((48, 64, 3), 30 * index, dtype=np.uint8))
            recorder.add_video_frame(camera_id, timestamp)
        video.stop()
        cap = cv2.VideoCapture(video_path)
        try:
            assert cap.isOpened()
            assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(stamps)
        finally:
            cap.release()
    recorder.stop()

    window = make_window()
    window._start_playback(path)
    window._timer.stop()
    ctrl = window._review_ctrl
    assert ctrl.total_frames == 4
    ctrl.seek(1)
    assert ctrl.current_timestamp == pytest.approx(10.04)
    assert window._force_sample_for_frame(1, 4) is None
    ctrl.seek(2)
    assert ctrl.current_timestamp == pytest.approx(10.10)
    assert window._force_sample_for_frame(2, 4).total_kg == 100
    assert ctrl._file_next_frame["cam_1"] == 2
    window._exit_review()


def test_batch_size_does_not_change_analysis_results(make_window, clock):
    def run(interval):
        clock[0] += 10
        origin = clock[0]
        window = make_window(SimulatorBackend(100, "driver"))
        window._on_start_recording()
        recorder = window._recorder
        for i in range(1, round(8.4 / interval) + 1):
            clock[0] = origin + i * interval
            window._tick()
        window._on_stop_record()
        path = recorder.stop()
        with open(path, newline="") as handle:
            rows = list(csv.DictReader(handle))
        meta = load_sync_metadata(path)
        return rows, [round(e["monotonic_s"] - origin, 4) for e in meta["events"] if e["kind"] == "impact"]

    single, single_impacts = run(0.01)
    batched, batched_impacts = run(0.03)
    assert len(single) == len(batched) == 841
    assert single_impacts == batched_impacts
    assert len(single_impacts) >= 2
    for a, b in zip(single, batched):
        for name in ("total_kg", "compression_ratio", "compression_angle_deg", "torque_nm"):
            assert a[name] == b[name]


def test_reconnect_and_manual_tare_discard_previous_offsets(make_window, clock):
    first = QueueBoard()
    window = make_window(first)
    first.readings.extend(SensorReading(1,1,1,1,100+i*.01) for i in range(10))
    window._tick()
    assert len(window._tare_samples) == 10
    second = QueueBoard()
    window._start_backend(second)
    window._timer.stop()
    assert window._auto_tare_pending and not window._tare_samples
    window._on_tare()
    assert not window._auto_tare_pending
    second.readings.extend(SensorReading(.5,.5,.5,.5,101+i*.01) for i in range(50))
    for _ in range(5):
        window._tick()
    assert window._tare_offsets.top_left == .5
    assert not window._tare_collecting and not window._auto_tare_pending


def test_auto_capture_uses_shared_finalization_and_preroll(make_window, clock):
    window = make_window(SimulatorBackend())
    window._start_preroll()
    clock[0] += 0.05
    window._tick()
    window._on_audio_trigger(clock[0])
    recorder = window._recorder
    path = recorder._path
    assert load_sync_metadata(path)["stop_monotonic_s"] is None
    clock[0] += 0.05
    window._tick()
    window._on_auto_capture_complete()
    metadata = load_sync_metadata(path)
    assert metadata["stop_monotonic_s"] is not None
    assert metadata["sample_count"] == 11
    assert metadata["capture_context"]["backend"] == "SimulatorBackend"
    assert metadata["capture_context"]["bodyweight_kg"] == 80
    assert metadata["events"][0]["source"] == "audio_threshold"
    assert window._recorder is None
    assert window._cop_preroll is not None

def test_responsive_dashboard_matrix(make_window, qt_app, monkeypatch):
    """Real Qt layout, including every theme and a small effective viewport."""
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton
    from wbb_golf.ui import theme
    from wbb_golf.ui.metric_registry import METRIC_REGISTRY

    previous_font = qt_app.font()
    previous_mode = theme.current_mode()
    monkeypatch.setattr(theme, "_save", lambda: None)
    if os.name == "nt":
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeuib.ttf")
        qt_app.setFont(QFont("Segoe UI", 9))
    window = make_window(SimulatorBackend())
    window.show()
    try:
        for mode in theme.available_themes():
            theme.set_mode(mode)
            for width, height in [(640, 360), (900, 600), (960, 540), (1280, 720), (1920, 1080)]:
                window.resize(width, height)
                for _ in range(3):
                    qt_app.processEvents()
                assert window.width() == width and window.height() == height
                for button in window._controls.findChildren(QPushButton):
                    if button.isVisible() and button.text():
                        option = QStyleOptionButton()
                        button.initStyleOption(option)
                        rect = button.style().subElementRect(QStyle.SE_PushButtonContents, option, button)
                        assert rect.width() >= button.fontMetrics().horizontalAdvance(button.text()), button.text()
                        assert rect.height() >= button.fontMetrics().height(), button.text()
                colors = theme.current_theme()
                for color in ("white", "#00cc66", "#cc3333", "orange", "gray"):
                    assert theme.contrast_ratio(theme.readable_color(color, colors["panel_bg"]), colors["panel_bg"]) >= 4.5
        window.resize(640, 360)
        metrics = window._key_metrics
        metrics.rebuild(list(METRIC_REGISTRY))
        for _ in range(3):
            qt_app.processEvents()
        assert window.width() == 640
        assert metrics._scroll.horizontalScrollBar().maximum() > 0
        metrics._scroll.ensureWidgetVisible(metrics._cells[-1][1])
        assert metrics._scroll.horizontalScrollBar().value() > 0
        assert window._viz_tabs._compact_dock_state is not None
        window.resize(1280, 720)
        for _ in range(3):
            qt_app.processEvents()
        assert window._viz_tabs._compact_dock_state is None
    finally:
        theme.set_mode(previous_mode)
        qt_app.setFont(previous_font)

def test_failed_board_candidate_preserves_working_backend(make_window):
    previous = QueueBoard()
    window = make_window(previous)

    class FailingBoard(QueueBoard):
        def open(self):
            super().open()
            raise OSError("board handshake failed")

    broken = FailingBoard()
    with pytest.raises(OSError, match="handshake"):
        window._start_backend(broken)
    assert previous.is_open and window._backend is previous
    assert not broken.is_open

    first = QueueBoard()
    with pytest.raises(OSError, match="handshake"):
        window._connect_dual_wbb(first, broken)
    assert not first.is_open and not broken.is_open
    assert window._backend is previous and previous.is_open


def test_force_status_reports_invalid_stale_and_recovery(make_window, clock):
    board = QueueBoard()
    window = make_window(board)
    # Complete the startup tare with unloaded samples.
    for _ in range(50):
        clock[0] += 0.02
        board.readings.append(SensorReading(0, 0, 0, 0, clock[0]))
        window._tick()
    badge = window._controls._data_state
    assert "unavailable" in badge.toolTip()
    board.readings.append(SensorReading(20, 20, 20, 20, clock[0]))
    window._tick()
    assert badge.toolTip() == "Live force data"
    clock[0] += 1.01
    window._tick()
    assert "stale" in badge.toolTip()
    board.readings.append(SensorReading(20, 20, 20, 20, clock[0]))
    window._tick()
    assert badge.toolTip() == "Live force data"
    board.close()
    window._tick()
    assert "No live force data" in badge.toolTip()


def test_compact_layout_saves_normal_docks_and_toolbar_focus(make_window, qt_app, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton, QComboBox
    window = make_window(SimulatorBackend())
    window.show()
    window.resize(1280, 720)
    for _ in range(3):
        qt_app.processEvents()
    dashboard = window._viz_tabs
    saved = []
    monkeypatch.setattr(dashboard_container, "save_dashboard_layout", saved.append)
    window.resize(640, 360)
    for _ in range(3):
        qt_app.processEvents()
    assert dashboard._compact_dock_state is not None
    dashboard.save_layout()
    assert saved[-1] == dashboard._compact_dock_state
    window.resize(1280, 720)
    for _ in range(3):
        qt_app.processEvents()
    assert dashboard._compact_dock_state is None
    for control in window._controls.findChildren(QPushButton) + window._controls.findChildren(QComboBox):
        if control.isVisible():
            assert control.focusPolicy() != Qt.NoFocus
            assert control.accessibleName() or getattr(control, "text", lambda: "")()
import pytest
from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPCalculator

def test_heatmap_fixed_distribution_scale(qt_app):
    from wbb_golf.ui.heat_map import HeatMapWidget
    calc = CoPCalculator()
    widget = HeatMapWidget()
    widget.show()
    widget.update(calc.compute(SensorReading(20, 20, 20, 20, 0)))
    assert widget._image.image.min() == pytest.approx(.25)
    widget.update(calc.compute(SensorReading(40, 40, 40, 40, 1)))
    assert widget._image.image.max() == pytest.approx(.25)
    widget.close()

def test_heatmap_fixed_loading_scale(qt_app):
    from wbb_golf.ui.heat_map import HeatMapWidget
    calc = CoPCalculator()
    widget = HeatMapWidget(mode="loading")
    widget.show()
    widget.update(calc.compute(SensorReading(10, 10, 10, 10, 0)))
    assert widget._image.image.max() == pytest.approx(.2)
    widget.update(calc.compute(SensorReading(20, 20, 20, 20, 1)))
    assert widget._image.image.max() == pytest.approx(.4)
    widget.close()

def test_visual_selector_preserves_classic_and_recording_mode(make_window, qt_app):
    from wbb_golf.ui.visual_registry import CLASSIC, VISUALS
    from wbb_golf.processing.swing import SwingPhase
    window = make_window(SimulatorBackend())
    dash = window._viz_tabs
    window.show()
    qt_app.processEvents()
    assert {slot: panel.key for slot, panel in dash._visual_panels.items()} == CLASSIC
    panel = dash._visual_panels["lop"]
    sample = CoPCalculator().compute(SensorReading(10, 20, 30, 40, 0))
    for key in VISUALS:
        panel.select(key)
        panel.update_sample(sample, SwingPhase.ADDRESS)
        assert panel.key == key
    window._on_record()
    assert panel.key == "vertical"
    dash.exit_recording_mode()
    assert panel.key == "vertical"
    panel.select("pressure_map")
    assert panel.stack.currentWidget() is dash._pressure_line

def test_gallery_uses_one_sample_for_all_views(qt_app, monkeypatch):
    import wbb_golf.ui.visualization_gallery as gallery
    seen = []
    monkeypatch.setattr(gallery, "feed_visual", lambda widget, key, sample, phase: seen.append((key, sample, phase)))
    dialog = gallery.VisualizationGallery()
    dialog.timer.stop()
    seen.clear()
    dialog.advance()
    assert len(seen) == len(gallery.VISUALS)
    assert len({id(item[1]) for item in seen}) == 1
    assert len({item[2] for item in seen}) == 1
    dialog.reject()

def test_comparison_dialog_and_force_only_library(qt_app, tmp_path, monkeypatch):
    from wbb_golf.ui.comparison_dialog import ComparisonDialog
    from wbb_golf.ui.shot_library_dialog import _scan_shots
    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start()
    calc = CoPCalculator()
    for i in range(5):
        recorder.write(calc.compute(SensorReading(20+i, 20, 20, 20, i*.05)))
    recorder.stop()
    assert len(_scan_shots(str(tmp_path))) == 1
    dialog = ComparisonDialog(current=path)
    dialog.open_recording("reference", path)
    assert len(dialog.plot.listDataItems()) == 2
    dialog.subject.setCurrentIndex(0)
    dialog.slider.setValue(2)
    dialog.checkpoint.setCurrentText("Impact")
    dialog.set_checkpoint()
    assert dialog.current.checkpoints["Impact"] == 2
    dialog.favorite.setChecked(True)
    assert _scan_shots(str(tmp_path))[0]["reference"]
    dialog.reject()

def test_loaded_and_duplicate_samples_never_complete_tare(make_window, clock):
    board = QueueBoard()
    window = make_window(board)
    for i in range(60):
        clock[0] += .01
        board.readings.append(SensorReading(25,25,25,25,clock[0]))
        window._tick()
    assert window._tare_collecting
    assert window._tare_offsets is None
    empty = SensorReading(.1,.2,.3,.4,clock[0])
    for _ in range(60):
        board.readings.append(empty)
        window._tick()
    assert len(window._tare_samples) == 1
    for _ in range(49):
        clock[0] += .01
        board.readings.append(SensorReading(.1,.2,.3,.4,clock[0]))
        window._tick()
    assert not window._tare_collecting
    assert window._tare_offsets.top_left == pytest.approx(.1)


def test_board_assignment_waits_for_fresh_unloaded_pairs(qt_app):
    from wbb_golf.ui.board_assign_dialog import BoardAssignDialog
    a,b = QueueBoard(), QueueBoard()
    dialog = BoardAssignDialog(a,b)
    dialog._timer.stop()
    for t, x, y in [(1,20,0),(2,20,20),(3,20,20),(4,0,0),(4,0,0),(5,0,0)]:
        a.readings.append(SensorReading(x,0,0,0,t))
        b.readings.append(SensorReading(y,0,0,0,t))
        dialog._poll()
        if t < 5:
            assert dialog.result() != BoardAssignDialog.DialogCode.Accepted
    assert dialog.result() == BoardAssignDialog.DialogCode.Accepted

def test_all_history_visuals_break_at_invalid_sample(make_window, qt_app):
    import math
    from wbb_golf.processing.swing import SwingPhase
    window = make_window(SimulatorBackend())
    dash = window._viz_tabs
    panel = dash._visual_panels["lop"]
    calc = CoPCalculator()
    for key in ("pressure", "balance", "vertical", "pressure_map", "heat_distribution", "foot_load", "quadrants"):
        panel.select(key)
    dash.update(calc.compute(SensorReading(20,20,20,20,1.0)), SwingPhase.ADDRESS)
    dash.mark_invalid(1.01)
    for key in ("pressure", "balance"):
        widget = panel._widgets[key]
        arr = widget._left_pct if key == "pressure" else widget._left_y
        assert math.isnan(arr[-1])
    assert math.isnan(panel._widgets["vertical"]._points[-1][1])
    assert not panel._widgets["pressure_map"]._trail_ts
    assert panel._widgets["foot_load"]._labels[0].text() == "Left: —"
    dash.update(calc.compute(SensorReading(30,20,30,20,1.02)), SwingPhase.ADDRESS)
    assert math.isnan(panel._widgets["pressure"]._left_pct[-2])
    assert math.isnan(panel._widgets["vertical"]._points[-2][1])
    assert panel._widgets["pressure_map"]._trail_ts == [1.02]

def test_dual_diagnostics_identifies_rate_skew_rejection_and_interruption(make_window, clock):
    from wbb_golf.board.dual_wbb_backend import DualWbbBackend
    left, right = QueueBoard(), QueueBoard()
    window = make_window(DualWbbBackend(left, right))
    window._on_record()
    window._on_start_recording()
    path = window._recorder._path
    # Reject one old left timestamp, then accept two fresh pairs.
    left.readings.extend([SensorReading(0,0,0,0,100.0),
                          SensorReading(0,0,0,0,100.09),
                          SensorReading(0,0,0,0,100.11)])
    right.readings.extend([SensorReading(0,0,0,0,100.1),
                           SensorReading(0,0,0,0,100.12)])
    clock[0] = 100.12
    window._tick()
    window._tick()
    right.close()
    window._tick()
    window._on_stop_record()
    meta = load_sync_metadata(path)
    context = meta["capture_context"]
    start = context["board_diagnostics_start"]
    end = context["board_diagnostics_end"]
    assert start["accepted_pairs"] == 0
    assert end["accepted_pairs"] == 2
    assert end["rejected_for_skew"] == 1
    assert end["mean_pair_skew_s"] == pytest.approx(.01)
    assert end["left"]["host_rate_hz"] > 0
    assert end["right"]["host_rate_hz"] > 0
    assert end["connection_interruptions_observed"] == 1
