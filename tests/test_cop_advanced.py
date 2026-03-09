"""Tests for CoP advanced features: body-weight normalization, noise gate, stability."""

import math

import pytest

from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import (
    BodyWeightNormalizer,
    CoPCalculator,
    CoPStabilityMetric,
)


def _reading(tl=10.0, tr=10.0, bl=10.0, br=10.0, ts=0.0) -> SensorReading:
    return SensorReading(top_left=tl, top_right=tr,
                         bottom_left=bl, bottom_right=br, timestamp=ts)


# ---- BodyWeightNormalizer ----

class TestBodyWeightNormalizer:
    def test_auto_calibrate_after_n_samples(self):
        bw = BodyWeightNormalizer()
        assert not bw.is_calibrated
        for _ in range(60):
            bw.feed(80.0)
        assert bw.is_calibrated
        assert bw.bodyweight_kg == pytest.approx(80.0)

    def test_normalize_returns_fraction(self):
        bw = BodyWeightNormalizer()
        bw.calibrate(80.0)
        assert bw.normalize(80.0) == pytest.approx(1.0)
        assert bw.normalize(120.0) == pytest.approx(1.5)
        assert bw.normalize(40.0) == pytest.approx(0.5)

    def test_normalize_before_calibration(self):
        bw = BodyWeightNormalizer()
        assert bw.normalize(80.0) == pytest.approx(0.0)

    def test_manual_calibrate(self):
        bw = BodyWeightNormalizer()
        bw.calibrate(75.0)
        assert bw.is_calibrated
        assert bw.bodyweight_kg == pytest.approx(75.0)

    def test_feed_stops_after_calibration(self):
        bw = BodyWeightNormalizer()
        bw.calibrate(80.0)
        # Further feeds should not change bodyweight
        for _ in range(100):
            bw.feed(50.0)
        assert bw.bodyweight_kg == pytest.approx(80.0)

    def test_reset(self):
        bw = BodyWeightNormalizer()
        bw.calibrate(80.0)
        bw.reset()
        assert not bw.is_calibrated
        assert bw.bodyweight_kg == pytest.approx(0.0)

    def test_averaging(self):
        bw = BodyWeightNormalizer()
        for i in range(60):
            bw.feed(78.0 + (i % 2) * 4.0)  # alternates 78 and 82
        assert bw.is_calibrated
        assert bw.bodyweight_kg == pytest.approx(80.0)


# ---- CoPCalculator noise gate ----

class TestCoPNoiseGate:
    def test_no_noise_gate_by_default(self):
        calc = CoPCalculator()
        r = _reading(tl=0.2, tr=0.2, bl=0.2, br=0.2)
        s = calc.compute(r)
        assert s is not None
        assert s.total_kg == pytest.approx(0.8)

    def test_noise_gate_zeros_small_sensors(self):
        calc = CoPCalculator(noise_floor_kg=1.0)
        # Only tr is above noise floor
        r = _reading(tl=0.5, tr=5.0, bl=0.3, br=0.2)
        s = calc.compute(r)
        assert s is not None
        # Only tr should contribute
        assert s.total_kg == pytest.approx(5.0)

    def test_noise_gate_all_below_returns_none(self):
        calc = CoPCalculator(noise_floor_kg=5.0)
        r = _reading(tl=1.0, tr=1.0, bl=1.0, br=1.0)
        s = calc.compute(r)
        # Total after gating = 0, below MIN_TOTAL
        assert s is None

    def test_set_from_bodyweight(self):
        calc = CoPCalculator()
        calc.set_noise_floor_from_bodyweight(80.0)
        assert calc.noise_floor_kg == pytest.approx(4.0)  # 5% of 80

    def test_noise_floor_setter_clamps(self):
        calc = CoPCalculator()
        calc.noise_floor_kg = -5.0
        assert calc.noise_floor_kg == pytest.approx(0.0)

    def test_cop_shifts_with_noise_gate(self):
        """Gating a weak sensor should shift CoP away from it."""
        calc_no_gate = CoPCalculator()
        calc_gate = CoPCalculator(noise_floor_kg=2.0)
        # Left sensors weak (1 kg each), right sensors strong (10 kg each)
        r = _reading(tl=1.0, tr=10.0, bl=1.0, br=10.0)
        s_no_gate = calc_no_gate.compute(r)
        s_gate = calc_gate.compute(r)
        # With gate, left sensors zeroed → CoP shifts further right
        assert s_gate.cop_x > s_no_gate.cop_x


# ---- CoPStabilityMetric ----

class TestCoPStability:
    def test_stable_point_zero_sway(self):
        stab = CoPStabilityMetric()
        for _ in range(100):
            stab.update(0.0, 0.0)
        assert stab.rms_sway_mm == pytest.approx(0.0)

    def test_oscillating_point_nonzero_sway(self):
        stab = CoPStabilityMetric()
        for i in range(100):
            x = 5.0 if i % 2 == 0 else -5.0
            stab.update(x, 0.0)
        assert stab.rms_sway_mm == pytest.approx(5.0)

    def test_path_length_straight_line(self):
        stab = CoPStabilityMetric()
        for i in range(11):
            stab.update(float(i), 0.0)
        # Path length: 10 steps of 1mm each = 10mm
        assert stab.path_length_mm == pytest.approx(10.0)

    def test_path_length_diagonal(self):
        stab = CoPStabilityMetric()
        stab.update(0.0, 0.0)
        stab.update(3.0, 4.0)
        assert stab.path_length_mm == pytest.approx(5.0)

    def test_reset(self):
        stab = CoPStabilityMetric()
        for i in range(50):
            stab.update(float(i), float(i))
        stab.reset()
        assert stab.rms_sway_mm == pytest.approx(0.0)
        assert stab.path_length_mm == pytest.approx(0.0)
        assert stab.sample_count == 0

    def test_window_caps_buffer(self):
        stab = CoPStabilityMetric(window=10)
        for i in range(100):
            stab.update(float(i), 0.0)
        assert stab.sample_count == 10

    def test_few_samples(self):
        stab = CoPStabilityMetric()
        stab.update(1.0, 1.0)
        assert stab.rms_sway_mm == pytest.approx(0.0)

    def test_circular_sway(self):
        """Points on a circle should have RMS equal to radius."""
        stab = CoPStabilityMetric(window=1000)
        n = 360
        r = 10.0
        for i in range(n):
            angle = 2 * math.pi * i / n
            stab.update(r * math.cos(angle), r * math.sin(angle))
        # RMS of points on circle of radius r = r (since mean is ~0)
        assert stab.rms_sway_mm == pytest.approx(r, abs=0.1)
