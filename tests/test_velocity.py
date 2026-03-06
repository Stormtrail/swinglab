"""Tests for VelocityCalculator."""

import unittest

from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPSample
from wbb_golf.processing.velocity import VelocityCalculator


def _make_sample(cop_x: float, cop_y: float, timestamp: float) -> CoPSample:
    """Helper to create a CoPSample with given position and time."""
    return CoPSample(
        cop_x=cop_x, cop_y=cop_y, total_kg=80.0,
        pct_left=50.0, pct_right=50.0, pct_front=50.0, pct_back=50.0,
        timestamp=timestamp,
        raw=SensorReading(2000, 2000, 2000, 2000, timestamp),
    )


class TestVelocityCalculator(unittest.TestCase):

    def test_first_sample_returns_none(self):
        vc = VelocityCalculator()
        result = vc.update(_make_sample(0, 0, 1.0))
        self.assertIsNone(result)

    def test_constant_position_zero_speed(self):
        vc = VelocityCalculator()
        vc.update(_make_sample(100, 50, 1.0))
        v = vc.update(_make_sample(100, 50, 1.01))
        self.assertIsNotNone(v)
        self.assertAlmostEqual(v.dx_dt, 0.0)
        self.assertAlmostEqual(v.dy_dt, 0.0)
        self.assertAlmostEqual(v.speed, 0.0)

    def test_linear_motion_x(self):
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 1.0))
        v = vc.update(_make_sample(10, 0, 1.01))  # 10mm in 0.01s = 1000 mm/s
        self.assertIsNotNone(v)
        self.assertAlmostEqual(v.dx_dt, 1000.0, places=0)
        self.assertAlmostEqual(v.dy_dt, 0.0)
        # First speed value should equal raw speed (filter initializes to first value)
        self.assertAlmostEqual(v.speed, 1000.0, places=0)

    def test_linear_motion_y(self):
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 1.0))
        v = vc.update(_make_sample(0, 5, 1.01))  # 5mm in 0.01s = 500 mm/s
        self.assertIsNotNone(v)
        self.assertAlmostEqual(v.dy_dt, 500.0, places=0)

    def test_gap_detection_resets(self):
        """A time gap > 0.1s should reset and return None."""
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 1.0))
        v = vc.update(_make_sample(10, 0, 1.2))  # 0.2s gap
        self.assertIsNone(v)

    def test_negative_dt_resets(self):
        """Negative dt (timestamp goes backwards) should return None."""
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 2.0))
        v = vc.update(_make_sample(10, 0, 1.5))
        self.assertIsNone(v)

    def test_zero_dt_resets(self):
        """Zero dt should return None."""
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 1.0))
        v = vc.update(_make_sample(10, 0, 1.0))
        self.assertIsNone(v)

    def test_smoothing_reduces_speed_variation(self):
        """Smoothing filter should reduce noise in speed readings."""
        vc = VelocityCalculator(alpha=0.3)
        vc.update(_make_sample(0, 0, 1.0))

        # Alternating fast/slow movements
        speeds = []
        x = 0
        for i in range(20):
            dx = 10 if i % 2 == 0 else 1  # alternating 10mm and 1mm steps
            x += dx
            v = vc.update(_make_sample(x, 0, 1.0 + (i + 1) * 0.01))
            if v is not None:
                speeds.append(v.speed)

        # The smoothed speeds should have less variation than raw
        raw_speeds = [1000.0 if i % 2 == 0 else 100.0 for i in range(20)]
        smooth_range = max(speeds) - min(speeds)
        raw_range = max(raw_speeds) - min(raw_speeds)
        self.assertLess(smooth_range, raw_range)

    def test_reset_clears_state(self):
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 1.0))
        vc.reset()
        # After reset, first sample should return None again
        v = vc.update(_make_sample(10, 0, 1.01))
        self.assertIsNone(v)

    def test_diagonal_motion(self):
        vc = VelocityCalculator()
        vc.update(_make_sample(0, 0, 1.0))
        v = vc.update(_make_sample(3, 4, 1.01))  # 3mm and 4mm in 0.01s
        self.assertIsNotNone(v)
        self.assertAlmostEqual(v.dx_dt, 300.0, places=0)
        self.assertAlmostEqual(v.dy_dt, 400.0, places=0)
        # speed = sqrt(300^2 + 400^2) = 500
        self.assertAlmostEqual(v.speed, 500.0, places=0)


if __name__ == "__main__":
    unittest.main()
