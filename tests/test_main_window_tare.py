"""Regression coverage for tare handling in the live backend path."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from wbb_golf.board.base import BoardOrientation, SensorReading
from wbb_golf.board.simulator import SimulatorBackend
from wbb_golf.ui.main_window import MainWindow


@pytest.fixture
def window():
    return SimpleNamespace(
        _backend=None,
        _playback=None,
        _orientation=BoardOrientation.LANDSCAPE,
        _viz_tabs=Mock(),
        _swing_detector=Mock(),
        _velocity_calc=Mock(),
        _compression_calc=Mock(),
        _torque_calc=Mock(),
        _bw_norm=Mock(),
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
