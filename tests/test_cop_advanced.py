"""Tests for CoP advanced features: body-weight normalization, noise gate, stability, tare."""

import math

import pytest

from wbb_golf.board.base import SensorReading, TareOffsets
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


    def test_unstable_window_slides_until_load_is_stable(self):
        bw = BodyWeightNormalizer()
        for i in range(60):
            bw.feed(40.0 if i % 2 == 0 else 100.0)
        assert not bw.is_calibrated
        for _ in range(60):
            bw.feed(80.0)
        assert bw.bodyweight_kg == pytest.approx(80.0)

    @pytest.mark.parametrize("interrupting_load, eligible", [
        (0.0, True), (29.0, True), (float("nan"), True),
        (float("inf"), True), (80.0, False),
    ])
    def test_bad_or_non_address_sample_breaks_standing_window(self, interrupting_load, eligible):
        bw = BodyWeightNormalizer()
        for _ in range(59):
            bw.feed(80.0)
        bw.feed(interrupting_load, eligible=eligible)
        for _ in range(59):
            bw.feed(80.0)
        assert not bw.is_calibrated
        bw.feed(80.0)
        assert bw.is_calibrated

    def test_acquisition_gap_breaks_standing_window(self):
        bw = BodyWeightNormalizer()
        for i in range(59):
            bw.feed(80.0, timestamp=i / 60)
        bw.feed(80.0, timestamp=2.0)
        assert not bw.is_calibrated
        for i in range(1, 61):
            bw.feed(80.0, timestamp=2.0 + i / 60)
        assert bw.is_calibrated

    @pytest.mark.parametrize("rate", [30, 60, 100])
    def test_timestamped_calibration_requires_one_second(self, rate):
        bw = BodyWeightNormalizer()
        for i in range(rate):
            bw.feed(80.0, timestamp=i / rate)
        assert not bw.is_calibrated
        bw.feed(80.0, timestamp=1.0)
        assert bw.bodyweight_kg == pytest.approx(80.0)

    @pytest.mark.parametrize("weight", [0.0, -1.0, float("nan"), float("inf")])
    def test_manual_calibration_rejects_invalid_reference(self, weight):
        bw = BodyWeightNormalizer()
        with pytest.raises(ValueError):
            bw.calibrate(weight)
        assert not bw.is_calibrated


# ---- CoPCalculator noise gate ----

class TestCoPNoiseGate:
    def test_default_noise_floor_gates_drift(self):
        """Default noise floor (0.3 kg) filters post-tare drift (SHA-36)."""
        calc = CoPCalculator()
        # Small residuals below default noise floor are gated out
        r = _reading(tl=0.2, tr=0.2, bl=0.2, br=0.2)
        s = calc.compute(r)
        assert s is None  # all sensors gated, total below MIN_TOTAL

    def test_explicit_zero_noise_floor(self):
        """Explicit noise_floor_kg=0.0 passes all positive values."""
        calc = CoPCalculator(noise_floor_kg=0.0)
        r = _reading(tl=1.0, tr=1.0, bl=1.0, br=1.0)
        s = calc.compute(r)
        assert s is not None
        assert s.total_kg == pytest.approx(4.0)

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

    @pytest.mark.parametrize("weight", [80.0, 100.0])
    def test_small_legitimate_corner_load_is_preserved(self, weight):
        calc = CoPCalculator()
        bw = BodyWeightNormalizer()
        bw.calibrate(weight)
        # A 2 kg corner load is genuine loading, even for a heavier golfer.
        s = calc.compute(_reading(tl=2.0, tr=weight-2.0, bl=0.2, br=0.2))
        assert calc.noise_floor_kg == CoPCalculator.DEFAULT_NOISE_FLOOR
        assert s.left_kg == pytest.approx(2.0)
        assert bw.normalize(s.total_kg) == pytest.approx(1.0)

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


# ---- TareOffsets negative clamping (SHA-36) ----

class TestTareOffsetsClamping:
    def test_apply_clamps_negatives_to_zero(self):
        """Post-tare values must never go negative (physically impossible)."""
        offsets = TareOffsets(top_left=5.0, top_right=5.0,
                             bottom_left=5.0, bottom_right=5.0)
        # Reading below tare level → would produce negatives without clamping
        reading = _reading(tl=3.0, tr=4.0, bl=2.0, br=6.0)
        result = offsets.apply(reading)
        assert result.top_left == 0.0      # 3.0 - 5.0 → clamped to 0
        assert result.top_right == 0.0     # 4.0 - 5.0 → clamped to 0
        assert result.bottom_left == 0.0   # 2.0 - 5.0 → clamped to 0
        assert result.bottom_right == pytest.approx(1.0)  # 6.0 - 5.0 = 1.0

    def test_apply_preserves_positive_residuals(self):
        """Values above tare level pass through normally."""
        offsets = TareOffsets(top_left=2.0, top_right=2.0,
                             bottom_left=2.0, bottom_right=2.0)
        reading = _reading(tl=5.0, tr=7.0, bl=4.0, br=6.0)
        result = offsets.apply(reading)
        assert result.top_left == pytest.approx(3.0)
        assert result.top_right == pytest.approx(5.0)
        assert result.bottom_left == pytest.approx(2.0)
        assert result.bottom_right == pytest.approx(4.0)

    def test_asymmetric_drift_no_phantom_pressure(self):
        """SHA-36 scenario: asymmetric post-tare drift must not produce phantom readings.

        Without clamping, sensors that drift negative after tare reduce the
        denominator, inflating percentages on the positive side to 15-20%.
        With clamping + noise floor, these residuals are filtered out.
        """
        # Simulate tare offsets from calibration
        offsets = TareOffsets(top_left=10.0, top_right=10.0,
                             bottom_left=10.0, bottom_right=10.0)
        # Sensor drift: left sensors drift up slightly, right drift down
        drifted = _reading(tl=10.3, tr=9.8, bl=10.2, br=9.7)
        tared = offsets.apply(drifted)

        # Left sensors: small positive residuals (0.3, 0.2)
        assert tared.top_left == pytest.approx(0.3)
        assert tared.bottom_left == pytest.approx(0.2)
        # Right sensors: clamped to zero (would have been -0.2, -0.3)
        assert tared.top_right == 0.0
        assert tared.bottom_right == 0.0

        # CoPCalculator with default noise floor should reject this
        calc = CoPCalculator()
        sample = calc.compute(tared)
        assert sample is None  # residuals below noise floor + MIN_TOTAL


def test_rolling_stability_agrees_with_reference_after_eviction():
    points = [(float(i), float((i * 3) % 7)) for i in range(20)]
    stability = CoPStabilityMetric(window=3)
    for x, y in points:
        stability.update(x, y)
    last = points[-3:]
    expected = sum(math.hypot(b[0]-a[0], b[1]-a[1]) for a,b in zip(last,last[1:]))
    mean_x = sum(p[0] for p in last) / 3
    mean_y = sum(p[1] for p in last) / 3
    rms = math.sqrt(sum((x-mean_x)**2 + (y-mean_y)**2 for x,y in last)/3)
    assert stability.path_length_mm == pytest.approx(expected)
    assert stability.rms_sway_mm == pytest.approx(rms)


def test_rolling_stability_uses_elapsed_time_and_ignores_gap_segments():
    stability = CoPStabilityMetric(window=3000, duration_s=1.0)
    for i in range(201):
        stability.update(i, 0, i/100)
    assert stability.sample_count == 101
    assert stability.path_length_mm == pytest.approx(100)
    stability.interrupt()
    stability.update(1000, 0, 2.01)
    assert stability.path_length_mm == pytest.approx(99)
    stability.update(1001, 0, 2.02)
    assert stability.path_length_mm == pytest.approx(99)
    stability.update(2000, 0, 3.5)
    assert stability.sample_count == 1
    assert stability.path_length_mm == 0
