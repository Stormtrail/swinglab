"""Tests for TorqueCalculator."""

import unittest
from math import sqrt

from wbb_golf.board.base import SensorReading, BOARD_WIDTH, BOARD_LENGTH
from wbb_golf.processing.cop import CoPSample
from wbb_golf.processing.torque import TorqueCalculator, _EFF_ARM


def _make_sample(tl: float, tr: float, bl: float, br: float,
                 timestamp: float = 1.0) -> CoPSample:
    """Helper to create a CoPSample from raw corner values (centinewton-ish)."""
    total = tl + tr + bl + br
    if total < 1:
        total = 1  # avoid division by zero for test helpers
    return CoPSample(
        cop_x=0.0, cop_y=0.0, total_kg=total / 100.0,
        pct_left=50.0, pct_right=50.0, pct_front=50.0, pct_back=50.0,
        timestamp=timestamp,
        raw=SensorReading(tl, tr, bl, br, timestamp),
    )


class TestTorqueCalculator(unittest.TestCase):

    def test_equal_load_zero_torque(self):
        """All sensors equal → zero torque."""
        tc = TorqueCalculator()
        result = tc.update(_make_sample(2000, 2000, 2000, 2000))
        self.assertAlmostEqual(result.torque_nm, 0.0)

    def test_positive_diagonal(self):
        """TR+BL heavy → positive torque (clockwise / backswing)."""
        tc = TorqueCalculator()
        result = tc.update(_make_sample(1000, 3000, 3000, 1000))
        self.assertGreater(result.torque_nm, 0.0)

    def test_negative_diagonal(self):
        """TL+BR heavy → negative torque (counter-clockwise / downswing)."""
        tc = TorqueCalculator()
        result = tc.update(_make_sample(3000, 1000, 1000, 3000))
        self.assertLess(result.torque_nm, 0.0)

    def test_symmetry_swap_negates(self):
        """Swapping diagonals should negate the torque."""
        tc1 = TorqueCalculator()
        tc2 = TorqueCalculator()
        r1 = tc1.update(_make_sample(1000, 3000, 3000, 1000))
        r2 = tc2.update(_make_sample(3000, 1000, 1000, 3000))
        self.assertAlmostEqual(r1.torque_nm, -r2.torque_nm)

    def test_known_value(self):
        """Hand-computed result against the formula."""
        # tl=1000, tr=2000, bl=2000, br=1000
        # Newtons: f_tl=100, f_tr=200, f_bl=200, f_br=100
        # diag_diff = (200+200) - (100+100) = 200 N
        # EFF_ARM = sqrt(216.5^2 + 119^2) / 1000 ≈ 0.24706 m
        # torque = 200 * EFF_ARM / 2 = 100 * EFF_ARM
        expected = 200.0 * _EFF_ARM / 2.0
        tc = TorqueCalculator(alpha=1.0)  # no smoothing
        result = tc.update(_make_sample(1000, 2000, 2000, 1000))
        self.assertAlmostEqual(result.torque_nm, expected, places=4)

    def test_always_returns_result(self):
        """update() should never return None."""
        tc = TorqueCalculator()
        result = tc.update(_make_sample(2000, 2000, 2000, 2000))
        self.assertIsNotNone(result)

    def test_timestamp_propagated(self):
        """Output timestamp should match input sample."""
        tc = TorqueCalculator()
        result = tc.update(_make_sample(2000, 2000, 2000, 2000, timestamp=42.5))
        self.assertEqual(result.timestamp, 42.5)

    def test_smoothing_reduces_noise(self):
        """Low-pass filter should reduce variation in noisy readings."""
        tc = TorqueCalculator(alpha=0.3)
        torques = []
        for i in range(20):
            # Alternate between positive and negative diagonal loading
            if i % 2 == 0:
                s = _make_sample(1000, 3000, 3000, 1000, timestamp=1.0 + i * 0.01)
            else:
                s = _make_sample(3000, 1000, 1000, 3000, timestamp=1.0 + i * 0.01)
            result = tc.update(s)
            torques.append(result.torque_nm)

        # Compute what the raw (unfiltered) range would be
        tc_raw = TorqueCalculator(alpha=1.0)  # alpha=1 → no smoothing
        raw_torques = []
        for i in range(20):
            if i % 2 == 0:
                s = _make_sample(1000, 3000, 3000, 1000, timestamp=1.0 + i * 0.01)
            else:
                s = _make_sample(3000, 1000, 1000, 3000, timestamp=1.0 + i * 0.01)
            result = tc_raw.update(s)
            raw_torques.append(result.torque_nm)

        smooth_range = max(torques) - min(torques)
        raw_range = max(raw_torques) - min(raw_torques)
        self.assertLess(smooth_range, raw_range)

    def test_reset_clears_filter_state(self):
        """After reset, filter should re-initialise on the next sample."""
        tc = TorqueCalculator(alpha=0.3)
        # Feed several positive-torque samples to build up filter state
        for i in range(10):
            tc.update(_make_sample(1000, 3000, 3000, 1000, timestamp=1.0 + i * 0.01))
        tc.reset()
        # After reset, a zero-torque sample should give exactly zero
        result = tc.update(_make_sample(2000, 2000, 2000, 2000, timestamp=2.0))
        self.assertAlmostEqual(result.torque_nm, 0.0)

    def test_partial_asymmetry_proportional(self):
        """A small diagonal asymmetry should give proportionally smaller torque."""
        tc1 = TorqueCalculator(alpha=1.0)
        tc2 = TorqueCalculator(alpha=1.0)
        # Small asymmetry
        r_small = tc1.update(_make_sample(1900, 2100, 2100, 1900))
        # Large asymmetry
        r_large = tc2.update(_make_sample(1000, 3000, 3000, 1000))
        self.assertGreater(abs(r_large.torque_nm), abs(r_small.torque_nm))
        # Both should be positive
        self.assertGreater(r_small.torque_nm, 0.0)
        self.assertGreater(r_large.torque_nm, 0.0)


if __name__ == "__main__":
    unittest.main()
