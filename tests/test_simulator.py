"""Deterministic acquisition and known synthetic-load reference tests."""

import pytest

from wbb_golf.board.simulator import SimulatorBackend
from wbb_golf.processing.cop import CoPCalculator


@pytest.fixture
def clock(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("wbb_golf.board.simulator.time.monotonic", lambda: now[0])
    return now


def capture(backend, clock, start, poll_offsets):
    clock[0] = start
    backend.open()
    readings = []
    for offset in poll_offsets:
        clock[0] = start + offset
        while (reading := backend.read()) is not None:
            readings.append(reading)
    backend.close()
    assert backend.read() is None
    return readings


def loads(reading):
    return reading.top_left, reading.top_right, reading.bottom_left, reading.bottom_right


def test_repeatable_sample_grid_despite_irregular_polls(clock):
    backend = SimulatorBackend()
    regular = capture(backend, clock, 100.0, [i / 100 for i in range(301)])
    irregular = capture(backend, clock, 250.0, [0.0, 0.017, 0.08, 0.51, 2.04, 3.0])
    assert len(regular) == len(irregular) == 301
    assert [loads(r) for r in regular] == [loads(r) for r in irregular]
    assert loads(regular[0]) == loads(regular[-1])
    assert [r.timestamp - 100.0 for r in regular] == pytest.approx([i / 100 for i in range(301)])
    assert [r.timestamp - 250.0 for r in irregular] == pytest.approx([i / 100 for i in range(301)])


@pytest.mark.parametrize("weight", [80.0, 100.0])
def test_constant_load_baseline(clock, weight):
    backend = SimulatorBackend(bodyweight_kg=weight)
    readings = capture(backend, clock, 100.0, [3.0])
    calc = CoPCalculator()
    for reading in readings:
        assert reading.total == pytest.approx(weight)
        sample = calc.compute(reading)
        assert sample is not None
        assert sample.total_kg == pytest.approx(weight)


@pytest.mark.parametrize("profile, amplitude", [
    ("driver", 1.0), ("iron", 0.75), ("chip", 0.35), ("putt", 0.12),
])
def test_dynamic_profiles_preserve_known_force_curve(clock, profile, amplitude):
    backend = SimulatorBackend(100.0, profile)
    readings = capture(backend, clock, 0.0, [4.0])
    assert len(readings) == 401
    totals = [r.total for r in readings]
    assert totals[:121] == pytest.approx([100.0] * 121)
    assert min(totals) == pytest.approx(100 * (1 - amplitude * 0.20))
    assert max(totals) == pytest.approx(100 * (1 + amplitude * 0.65))
    assert loads(readings[0]) == loads(readings[-1])
    assert all(min(loads(r)) >= 0 for r in readings)


def test_left_handed_mirrors_pressure_without_changing_total(clock):
    right = capture(SimulatorBackend(100, "driver", "right"), clock, 0.0, [4.0])
    left = capture(SimulatorBackend(100, "driver", "left"), clock, 5.0, [4.0])
    for r, l in zip(right, left):
        assert loads(l) == pytest.approx((r.top_right, r.top_left, r.bottom_right, r.bottom_left))
        assert l.total == pytest.approx(r.total)


@pytest.mark.parametrize("settings", [
    {"bodyweight_kg": 0}, {"bodyweight_kg": float("nan")},
    {"profile": "unknown"}, {"handedness": "unknown"},
])
def test_invalid_simulator_settings(settings):
    with pytest.raises(ValueError):
        SimulatorBackend(**settings)
