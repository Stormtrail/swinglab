"""Tests for StanceCalibrator."""

import unittest

from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPSample
from wbb_golf.processing.stance import StanceCalibrator, CalibrationState


def _make_sample(pct_left: float, pct_right: float, cop_x: float,
                 timestamp: float) -> CoPSample:
    """Create a CoPSample with specified L/R balance and CoP position."""
    total = 8000.0
    left = total * pct_left / 100.0
    right = total * pct_right / 100.0
    tl = left / 2
    bl = left / 2
    tr = right / 2
    br = right / 2
    return CoPSample(
        cop_x=cop_x, cop_y=0.0, total_kg=total / 100.0,
        pct_left=pct_left, pct_right=pct_right,
        pct_front=50.0, pct_back=50.0,
        timestamp=timestamp,
        raw=SensorReading(tl, tr, bl, br, timestamp),
    )


class TestStanceCalibrator(unittest.TestCase):

    def test_initial_state_is_idle(self):
        sc = StanceCalibrator()
        self.assertEqual(sc.state, CalibrationState.IDLE)
        self.assertIsNone(sc.stance_width_mm)

    def test_start_transitions_to_waiting_left(self):
        sc = StanceCalibrator()
        sc.start()
        self.assertEqual(sc.state, CalibrationState.WAITING_LEFT)
        self.assertIn("LEFT", sc.instruction.upper())

    def test_idle_ignores_samples(self):
        sc = StanceCalibrator()
        sample = _make_sample(90, 10, -100, 1.0)
        sc.update(sample)
        self.assertEqual(sc.state, CalibrationState.IDLE)

    def test_full_calibration_sequence(self):
        sc = StanceCalibrator()
        sc.start()

        # Shift weight left (>85%) for 1+ second
        t = 1.0
        for _ in range(110):  # 1.1 seconds at 100 Hz
            sc.update(_make_sample(90, 10, -150, t))
            t += 0.01

        self.assertEqual(sc.state, CalibrationState.WAITING_RIGHT)
        self.assertIn("RIGHT", sc.instruction.upper())

        # Shift weight right (>85%) for 1+ second
        for _ in range(110):
            sc.update(_make_sample(10, 90, 150, t))
            t += 0.01

        self.assertEqual(sc.state, CalibrationState.DONE)
        self.assertIsNotNone(sc.stance_width_mm)
        self.assertAlmostEqual(sc.stance_width_mm, 300.0, places=0)

    def test_weight_drop_resets_hold(self):
        """If weight drops below threshold, hold timer resets."""
        sc = StanceCalibrator()
        sc.start()

        t = 1.0
        # Hold left for 0.5s
        for _ in range(50):
            sc.update(_make_sample(90, 10, -150, t))
            t += 0.01
        # Drop below threshold
        sc.update(_make_sample(50, 50, 0, t))
        t += 0.01
        # Still waiting for left
        self.assertEqual(sc.state, CalibrationState.WAITING_LEFT)

        # Now hold for full 1s
        for _ in range(110):
            sc.update(_make_sample(90, 10, -150, t))
            t += 0.01
        self.assertEqual(sc.state, CalibrationState.WAITING_RIGHT)

    def test_reset_returns_to_idle(self):
        sc = StanceCalibrator()
        sc.start()
        self.assertEqual(sc.state, CalibrationState.WAITING_LEFT)
        sc.reset()
        self.assertEqual(sc.state, CalibrationState.IDLE)
        self.assertIsNone(sc.stance_width_mm)

    def test_stance_width_is_absolute(self):
        """Stance width should be positive regardless of which side is measured first."""
        sc = StanceCalibrator()
        sc.start()

        t = 1.0
        # Left foot at cop_x = 100 (unusual but valid)
        for _ in range(110):
            sc.update(_make_sample(90, 10, 100, t))
            t += 0.01

        # Right foot at cop_x = -50
        for _ in range(110):
            sc.update(_make_sample(10, 90, -50, t))
            t += 0.01

        self.assertEqual(sc.state, CalibrationState.DONE)
        self.assertAlmostEqual(sc.stance_width_mm, 150.0, places=0)

    def test_done_state_ignores_further_samples(self):
        sc = StanceCalibrator()
        sc.start()

        t = 1.0
        for _ in range(110):
            sc.update(_make_sample(90, 10, -100, t))
            t += 0.01
        for _ in range(110):
            sc.update(_make_sample(10, 90, 100, t))
            t += 0.01

        self.assertEqual(sc.state, CalibrationState.DONE)
        width = sc.stance_width_mm

        # More samples shouldn't change anything
        sc.update(_make_sample(90, 10, -200, t))
        self.assertEqual(sc.stance_width_mm, width)


if __name__ == "__main__":
    unittest.main()
