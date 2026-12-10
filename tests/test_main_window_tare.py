"""Regression coverage for tare handling in the live backend path."""

import csv
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from wbb_golf.board.base import BoardOrientation, SensorReading
from wbb_golf.board.simulator import SimulatorBackend
from wbb_golf.processing.compression import CompressionResult
from wbb_golf.processing.cop import BodyWeightNormalizer, CoPCalculator, InvalidCoPSample
from wbb_golf.processing.swing import SwingPhase
from wbb_golf.processing.torque import TorqueCalculator
from wbb_golf.recording.cop_preroll import CoPPreRollBuffer
from wbb_golf.recording.loader import load_recording
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.ui.main_window import MainWindow
from wbb_golf.ui.playback import PlaybackController


@pytest.fixture
def window():
    window = SimpleNamespace(
        _backend=None,
        _last_force_received=0,
        _playback=None,
        _recorder=None,
        _cop_preroll=None,
        _orientation=BoardOrientation.LANDSCAPE,
        _viz_tabs=Mock(),
        _swing_detector=Mock(),
        _velocity_calc=Mock(),
        _compression_calc=Mock(),
        _torque_calc=Mock(),
        _bw_norm=Mock(is_calibrated=False),
        _controls=Mock(),
        _timer=Mock(),
        _coach_collector=Mock(),
        _cop_stability=Mock(),
        _stance_calib=Mock(),
        _tare_collecting=False,
        _tare_samples=[],
        _cop_calc=Mock(**{"compute.return_value": None}),
    )
    window._reset_bodyweight = lambda: MainWindow._reset_bodyweight(window)
    window._reset_measurements = lambda: MainWindow._reset_measurements(window)
    return window


def test_simulator_preserves_generated_load_on_startup_and_manual_tare(window, monkeypatch):
    simulator = SimulatorBackend()
    window._bw_norm = BodyWeightNormalizer()
    # Start the simulator while the previous physical board is collecting tare.
    window._tare_collecting = True
    window._tare_samples = [SensorReading(1, 2, 3, 4, 0)]
    now = 100.0
    monkeypatch.setattr("wbb_golf.board.simulator.time.monotonic", lambda: now)
    MainWindow._start_backend(window, simulator)

    MainWindow._tick(window)
    settings = Mock()
    show_message = Mock()
    monkeypatch.setattr("wbb_golf.ui.main_window.QMessageBox.information", show_message)
    MainWindow._on_tare(window, settings)
    show_message.assert_called_once_with(
        settings, "Tare", "Tare is only available for physical boards."
    )
    for _ in range(60):
        now += 0.02
        MainWindow._tick(window)

    assert window._cop_calc.compute.call_count == 121
    for call in window._cop_calc.compute.call_args_list:
        reading = call.args[0]
        assert reading.total == pytest.approx(4 * simulator.BASE_LOAD)
    assert window._tare_offsets is None
    assert not window._tare_collecting
    assert window._tare_samples == []
    assert not window._auto_tare_pending
    assert window._bw_norm.bodyweight_kg == pytest.approx(80.0)


@pytest.mark.parametrize("manual", [False, True], ids=["automatic", "manual"])
def test_physical_backend_still_collects_and_applies_tare(window, manual):
    unloaded = SensorReading(.1, .2, .3, .4, 0)
    loaded = SensorReading(10.1, 20.2, 30.3, 40.4, 1)
    board = Mock(spec=["open", "is_open", "read"])
    board.read.side_effect = [SensorReading(unloaded.top_left, unloaded.top_right, unloaded.bottom_left, unloaded.bottom_right, i * .01) for i in range(50)] + [loaded, None]
    MainWindow._start_backend(window, board)
    if manual:
        # An established connection has already completed its automatic tare.
        window._auto_tare_pending = False
        MainWindow._on_tare(window)

    for _ in range(5):
        MainWindow._tick(window)
    window._cop_calc.compute.assert_not_called()
    window._controls.set_status.assert_called_with("Tare complete", "#00cc66")

    MainWindow._tick(window)
    assert window._cop_calc.compute.call_count == 1
    assert window._cop_calc.compute.call_args.args[0].total == pytest.approx(100)


def test_live_tick_records_compression_without_dropping_samples(window, tmp_path):
    first = SensorReading(20, 20, 20, 20, timestamp=1.0)
    second = SensorReading(25, 20, 20, 20, timestamp=1.02)
    board = Mock(spec=["open", "is_open", "read"])
    low = SensorReading(0.125, 0.1, 0.1, 0.1, timestamp=1.01)
    invalid = SensorReading(float("nan"), 20, 20, 20, timestamp=1.03)
    # A mixed batch with invalid readings between and after valid readings.
    readings = [first, low, second, invalid, None]
    board.read.side_effect = readings
    MainWindow._start_backend(window, board)
    window._auto_tare_pending = False
    result = CompressionResult(1.25, -37.5, first.timestamp)
    window._compression_calc.update.side_effect = [None, result, None, result]
    window._cop_calc = CoPCalculator()
    window._torque_calc = TorqueCalculator()
    window._cop_preroll = CoPPreRollBuffer()
    window._swing_detector.update.return_value = SwingPhase.FOLLOW_THROUGH
    window._velocity_calc.update.return_value = None
    window._stance_calib = Mock(stance_width_mm=None)
    window._cop_stability = Mock(sample_count=0)
    window._weight_bars = Mock()
    window._last_nova_values = {}
    window._last_pose_values = {}
    window._key_metrics = Mock()
    window._obs = None
    window._coach_collector = Mock()

    MainWindow._tick(window)
    buffered = window._cop_preroll.flush()
    assert [item.sample.timestamp for item in buffered] == [1.0, 1.01, 1.02, 1.03]
    assert [item.compression for item in buffered] == [None, None, result, None]
    assert [item.torque.timestamp if item.torque else None for item in buffered] == [
        1.0, None, 1.02, None
    ]
    assert buffered[1].sample == InvalidCoPSample(low, "cop_unavailable")
    assert buffered[3].sample.reason == "non_finite_load"
    assert [call.args[0] for call in window._swing_detector.update.call_args_list] == [buffered[0].sample, buffered[2].sample]

    # Another tick containing only invalid data still writes a row, but
    # must not advance swing analysis. A backend returning None adds no row.
    empty = SensorReading(0, 0, 0, 0, timestamp=1.04)
    board.read.side_effect = readings + [empty, None, None]
    window._torque_calc.reset()
    window._recorder = SwingRecorder(str(tmp_path))
    path = window._recorder.start()
    try:
        MainWindow._tick(window)
        MainWindow._tick(window)
        MainWindow._tick(window)
    finally:
        window._recorder.stop()

    with open(path, newline="") as recording:
        rows = list(csv.DictReader(recording))
    assert [float(row["timestamp"]) for row in rows] == [1.0, 1.01, 1.02, 1.03, 1.04]
    assert [row["cop_valid"] for row in rows] == ["1", "0", "1", "0", "0"]
    assert [row["invalid_reason"] for row in rows] == [
        "", "cop_unavailable", "", "non_finite_load", "cop_unavailable"
    ]
    assert [row["compression_ratio"] for row in rows] == ["", "", "1.250", "", ""]
    assert [row["compression_angle_deg"] for row in rows] == ["", "", "-37.5", "", ""]
    assert [bool(row["torque_nm"]) for row in rows] == [True, False, True, False, False]
    for index in (1, 3, 4):
        assert rows[index]["cop_x"] == rows[index]["cop_y"] == ""
        assert rows[index]["total_kg"] == rows[index]["pct_left"] == ""
    assert float(rows[1]["raw_tl"]) == 0.125
    assert window._swing_detector.update.call_count == 4
    assert len(window._cop_preroll) == 0

    loaded = load_recording(path)
    assert [entry.timestamp for entry in loaded] == [1.0, 1.01, 1.02, 1.03, 1.04]
    assert loaded[1] == InvalidCoPSample(low, "cop_unavailable")
    assert loaded[-1] == InvalidCoPSample(empty, "cop_unavailable")
    assert loaded[2].total_kg == 85

    # Verify legacy CSVs with neither validity nor per-foot columns load.
    legacy = tmp_path / "legacy.csv"
    fields = list(rows[0])[:12]
    with legacy.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerow(rows[0])
    old = load_recording(str(legacy))
    assert old[0].total_kg == 80
    assert old[0].left_kg == 40


def test_tare_and_nonfinite_samples_preserve_continuity(window):
    unloaded = SensorReading(0.1, 0.2, 0.3, 0.4, timestamp=1.0)
    invalid = SensorReading(float("inf"), 0, 0, 0, timestamp=1.01)
    board = Mock(spec=["open", "is_open", "read"])
    board.read.side_effect = [unloaded, invalid, None]
    MainWindow._start_backend(window, board)
    window._cop_preroll = CoPPreRollBuffer()

    MainWindow._tick(window)
    samples = window._cop_preroll.flush()
    assert [item.sample.reason for item in samples] == ["tare", "non_finite_load"]
    assert [item.sample.timestamp for item in samples] == [1.0, 1.01]
    assert window._tare_samples == []  # invalid sample breaks an unloaded tare window
    window._cop_calc.compute.assert_not_called()


def test_playback_preserves_invalid_slots_without_processing(window, monkeypatch):
    low = SensorReading(0, 0, 0, 0, timestamp=10.0)
    loaded = SensorReading(20, 20, 20, 20, timestamp=11.0)
    trailing = SensorReading(0, 0, 0, 0, timestamp=12.0)
    valid = CoPCalculator().compute(loaded)
    invalid_first = InvalidCoPSample(low, "cop_unavailable")
    invalid_last = InvalidCoPSample(trailing, "cop_unavailable")
    now = 100.0
    monkeypatch.setattr("wbb_golf.ui.playback.time.monotonic", lambda: now)
    playback = PlaybackController([invalid_first, valid, invalid_last])
    playback.start()
    window._playback = playback
    window._video_reader = Mock()
    window._show_playback_video_frame = Mock()
    MainWindow._tick(window)
    window._show_playback_video_frame.assert_called_once()
    window._torque_calc.update.assert_not_called()
    window._swing_detector.update.assert_not_called()
    now += 0.9
    assert playback.read() is None
    now += 0.1
    assert playback.read().total_kg == 80
    assert not playback.finished
    now += 0.9
    assert playback.read() is None
    now += 0.1
    assert playback.read() == invalid_last
    assert playback.finished


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_load_has_no_cop(value):
    assert CoPCalculator().compute(SensorReading(value, 20, 20, 20, 0)) is None
