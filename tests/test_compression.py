"""Tests for CompressionCalculator."""

import math
import unittest

from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPSample
from wbb_golf.processing.compression import CompressionCalculator, CompressionResult
from wbb_golf.processing.swing import SwingPhase
from wbb_golf.processing.velocity import CoPVelocity


def _make_sample(total_kg: float, timestamp: float) -> CoPSample:
    """Helper to create a CoPSample with the given total weight."""
    # Distribute weight evenly across sensors (total_kg * 100 / 4 per sensor)
    raw_per = total_kg * 100.0 / 4.0
    return CoPSample(
        cop_x=0.0, cop_y=0.0, total_kg=total_kg,
        pct_left=50.0, pct_right=50.0, pct_front=50.0, pct_back=50.0,
        timestamp=timestamp,
        raw=SensorReading(raw_per, raw_per, raw_per, raw_per, timestamp),
    )


def _make_velocity(dx_dt: float, dy_dt: float, timestamp: float) -> CoPVelocity:
    """Helper to create a CoPVelocity."""
    return CoPVelocity(
        dx_dt=dx_dt, dy_dt=dy_dt,
        speed=math.hypot(dx_dt, dy_dt),
        timestamp=timestamp,
    )


class TestCompressionCalculator(unittest.TestCase):

    def test_baseline_captured_during_address(self):
        """Baseline should accumulate during ADDRESS phase."""
        cc = CompressionCalculator()
        t = 1.0
        for _ in range(20):
            result = cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            self.assertIsNone(result)
            t += 0.01

    def test_peak_force_detected_during_downswing(self):
        """Peak force should be tracked during DOWNSWING/IMPACT."""
        cc = CompressionCalculator()
        t = 1.0

        # ADDRESS phase — establish baseline at 80 kg
        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        # BACKSWING — normal weight
        for _ in range(10):
            cc.update(_make_sample(78.0, t), SwingPhase.BACKSWING, None)
            t += 0.01

        # TRANSITION
        for _ in range(5):
            cc.update(_make_sample(80.0, t), SwingPhase.TRANSITION, None)
            t += 0.01

        # DOWNSWING — spike to ~104 kg (1.3x baseline)
        vel = _make_velocity(100.0, 50.0, t)
        for _ in range(15):
            cc.update(_make_sample(104.0, t), SwingPhase.DOWNSWING, vel)
            t += 0.01

        # IMPACT — even higher spike
        vel_peak = _make_velocity(200.0, 100.0, t)
        for _ in range(10):
            cc.update(_make_sample(110.0, t), SwingPhase.IMPACT, vel_peak)
            t += 0.01

        # FOLLOW_THROUGH — should finalize
        result = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result)
        # Peak should be above baseline ratio
        self.assertGreater(result.peak_force_ratio, 1.0)

    def test_correct_ratio_calculation(self):
        """Ratio should be peak_kg / baseline_kg."""
        cc = CompressionCalculator(filter_alpha=1.0)  # no smoothing for precise test
        t = 1.0

        # ADDRESS — baseline 80 kg
        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        # DOWNSWING — exactly 104 kg → ratio = 1.3
        vel = _make_velocity(100.0, 0.0, t)
        for _ in range(10):
            cc.update(_make_sample(104.0, t), SwingPhase.DOWNSWING, vel)
            t += 0.01

        # FOLLOW_THROUGH
        result = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.peak_force_ratio, 104.0 / 80.0, places=2)

    def test_angle_computed_from_velocity_at_peak(self):
        """Angle should be atan2(dy, dx) of velocity at peak force."""
        cc = CompressionCalculator(filter_alpha=1.0)
        t = 1.0

        # ADDRESS
        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        # DOWNSWING with known velocity direction
        # dx=100, dy=100 → angle = 45°
        vel = _make_velocity(100.0, 100.0, t)
        for _ in range(10):
            cc.update(_make_sample(100.0, t), SwingPhase.DOWNSWING, vel)
            t += 0.01

        result = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.angle_deg, 45.0, places=1)

    def test_angle_zero_degrees_when_moving_right(self):
        """Pure rightward velocity → 0°."""
        cc = CompressionCalculator(filter_alpha=1.0)
        t = 1.0

        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        vel = _make_velocity(200.0, 0.0, t)
        for _ in range(10):
            cc.update(_make_sample(100.0, t), SwingPhase.DOWNSWING, vel)
            t += 0.01

        result = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.angle_deg, 0.0, places=1)

    def test_angle_90_degrees_when_moving_forward(self):
        """Pure forward velocity → 90°."""
        cc = CompressionCalculator(filter_alpha=1.0)
        t = 1.0

        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        vel = _make_velocity(0.0, 200.0, t)
        for _ in range(10):
            cc.update(_make_sample(100.0, t), SwingPhase.DOWNSWING, vel)
            t += 0.01

        result = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.angle_deg, 90.0, places=1)

    def test_returns_none_until_follow_through(self):
        """No result should be returned until FOLLOW_THROUGH is reached."""
        cc = CompressionCalculator()
        t = 1.0

        # ADDRESS
        for _ in range(20):
            result = cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            self.assertIsNone(result)
            t += 0.01

        # DOWNSWING
        vel = _make_velocity(100.0, 50.0, t)
        for _ in range(10):
            result = cc.update(_make_sample(104.0, t), SwingPhase.DOWNSWING, vel)
            self.assertIsNone(result)
            t += 0.01

        # IMPACT
        for _ in range(5):
            result = cc.update(_make_sample(100.0, t), SwingPhase.IMPACT, vel)
            self.assertIsNone(result)
            t += 0.01

    def test_reset_clears_state(self):
        """After reset, calculator should start fresh."""
        cc = CompressionCalculator()
        t = 1.0

        # Build up some state
        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        cc.reset()

        # After reset, IDLE updates should return None
        result = cc.update(_make_sample(80.0, t), SwingPhase.IDLE, None)
        self.assertIsNone(result)
        self.assertIsNone(cc.result)

    def test_no_result_if_no_downswing(self):
        """If we go from ADDRESS directly to FOLLOW_THROUGH, no result."""
        cc = CompressionCalculator()
        t = 1.0

        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        # Skip straight to follow through without downswing
        result = cc.update(_make_sample(80.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNone(result)

    def test_insufficient_baseline_skips_swing(self):
        """If fewer than MIN_BASELINE_SAMPLES during ADDRESS, skip the swing."""
        cc = CompressionCalculator()
        t = 1.0

        # Only 5 ADDRESS samples (less than MIN_BASELINE_SAMPLES=10)
        for _ in range(5):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        # Jump to DOWNSWING — should reset to IDLE, not track
        vel = _make_velocity(100.0, 50.0, t)
        cc.update(_make_sample(104.0, t), SwingPhase.DOWNSWING, vel)

        # Follow through — no result since baseline was insufficient
        result = cc.update(_make_sample(75.0, t + 0.01), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNone(result)

    def test_no_velocity_gives_zero_angle(self):
        """If velocity is None at peak, angle should be 0."""
        cc = CompressionCalculator(filter_alpha=1.0)
        t = 1.0

        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01

        # DOWNSWING with no velocity
        for _ in range(10):
            cc.update(_make_sample(100.0, t), SwingPhase.DOWNSWING, None)
            t += 0.01

        result = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.angle_deg, 0.0)

    def test_second_swing_after_done(self):
        """Calculator should reset and track a second swing after DONE."""
        cc = CompressionCalculator(filter_alpha=1.0)
        t = 1.0

        # First swing
        for _ in range(20):
            cc.update(_make_sample(80.0, t), SwingPhase.ADDRESS, None)
            t += 0.01
        vel = _make_velocity(100.0, 0.0, t)
        for _ in range(10):
            cc.update(_make_sample(100.0, t), SwingPhase.DOWNSWING, vel)
            t += 0.01
        result1 = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result1)
        t += 0.01

        # Second swing — start ADDRESS again
        for _ in range(20):
            cc.update(_make_sample(85.0, t), SwingPhase.ADDRESS, None)
            t += 0.01
        vel2 = _make_velocity(0.0, 150.0, t)
        for _ in range(10):
            cc.update(_make_sample(110.0, t), SwingPhase.DOWNSWING, vel2)
            t += 0.01
        result2 = cc.update(_make_sample(75.0, t), SwingPhase.FOLLOW_THROUGH, None)
        self.assertIsNotNone(result2)
        # Second swing should use new baseline (85 kg)
        self.assertAlmostEqual(result2.peak_force_ratio, 110.0 / 85.0, places=2)
        self.assertAlmostEqual(result2.angle_deg, 90.0, places=1)


if __name__ == "__main__":
    unittest.main()
