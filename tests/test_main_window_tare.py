"""Regression coverage for tare handling in the live backend path."""

import csv
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from wbb_golf.board.base import BoardOrientation, SensorReading
from wbb_golf.board.simulator import SimulatorBackend
from wbb_golf.processing.compression import CompressionResult
from wbb_golf.processing.cop import CoPCalculator
from wbb_golf.processing.swing import SwingPhase
from wbb_golf.processing.torque import TorqueCalculator
from wbb_golf.recording.cop_preroll import CoPPreRollBuffer
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.ui.main_window import MainWindow


@pytest.fixture
def window():
    return SimpleNamespace(
        _backend=None,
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
        _tare_collecting=False,
        _tare_samples=[],
        _cop_calc=Mock(**{"compute.return_value": None}),
    )


def test_simulator_preserves_generated_load_on_startup_and_manual_tare(window, monkeypatch):
    simulator = SimulatorBackend()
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

    assert window._cop_calc.compute.call_count == 61
    for call in window._cop_calc.compute.call_args_list:
        reading = call.args[0]
        assert reading.total == pytest.approx(4 * simulator.BASE_LOAD)
    assert window._tare_offsets is None
    assert not window._tare_collecting
    assert window._tare_samples == []
    assert not window._auto_tare_pending


@pytest.mark.parametrize("manual", [False, True], ids=["automatic", "manual"])
def test_physical_backend_still_collects_and_applies_tare(window, manual):
    unloaded = SensorReading(1, 2, 3, 4, 0)
    loaded = SensorReading(11, 22, 33, 44, 1)
    board = Mock(spec=["open", "is_open", "read"])
    board.read.side_effect = [unloaded] * 50 + [loaded, None]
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
    window._cop_calc.compute.assert_called_once_with(SensorReading(10, 20, 30, 40, 1))


def test_live_tick_records_compression_without_dropping_samples(window, tmp_path):
    first = SensorReading(20, 20, 20, 20, timestamp=1.0)
    second = SensorReading(25, 20, 20, 20, timestamp=1.02)
    board = Mock(spec=["open", "is_open", "read"])
    board.read.side_effect = [first, second, None, None]
    MainWindow._start_backend(window, board)
    window._auto_tare_pending = False
    result = CompressionResult(1.25, -37.5, first.timestamp)
    window._compression_calc.update.return_value = result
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
    assert [item.sample.timestamp for item in buffered] == [1.0, 1.02]
    assert [item.compression for item in buffered] == [None, result]
    assert [item.torque.timestamp for item in buffered] == [1.0, 1.02]

    board.read.side_effect = [first, second, None]
    window._torque_calc.reset()
    window._recorder = SwingRecorder(str(tmp_path))
    path = window._recorder.start()
    try:
        MainWindow._tick(window)
    finally:
        window._recorder.stop()

    with open(path, newline="") as recording:
        rows = list(csv.DictReader(recording))
    assert [float(row["timestamp"]) for row in rows] == [1.0, 1.02]
    assert [row["compression_ratio"] for row in rows] == ["", "1.250"]
    assert [row["compression_angle_deg"] for row in rows] == ["", "-37.5"]
    assert all(row["torque_nm"] for row in rows)
    assert len(window._cop_preroll) == 0
