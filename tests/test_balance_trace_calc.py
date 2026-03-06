"""Tests for per-foot CoP_y calculation used in BalanceTraceWidget."""

import unittest

from wbb_golf.board.base import BOARD_LENGTH


def compute_per_foot_cop_y(tl: float, bl: float, tr: float, br: float):
    """Replicate the per-foot CoP_y calculation from BalanceTraceWidget."""
    hl = BOARD_LENGTH / 2
    left_total = tl + bl
    right_total = tr + br
    left_cop_y = hl * (tl - bl) / left_total if left_total > 1 else 0.0
    right_cop_y = hl * (tr - br) / right_total if right_total > 1 else 0.0
    return left_cop_y, right_cop_y


class TestPerFootCoPY(unittest.TestCase):

    def test_centered_load(self):
        """Equal load on all sensors → both CoP_y at 0."""
        left_y, right_y = compute_per_foot_cop_y(1000, 1000, 1000, 1000)
        self.assertAlmostEqual(left_y, 0.0)
        self.assertAlmostEqual(right_y, 0.0)

    def test_all_weight_front(self):
        """All weight on front sensors → CoP_y at +BOARD_LENGTH/2."""
        hl = BOARD_LENGTH / 2
        left_y, right_y = compute_per_foot_cop_y(2000, 0.1, 2000, 0.1)
        self.assertAlmostEqual(left_y, hl, places=0)
        self.assertAlmostEqual(right_y, hl, places=0)

    def test_all_weight_back(self):
        """All weight on back sensors → CoP_y at -BOARD_LENGTH/2."""
        hl = BOARD_LENGTH / 2
        left_y, right_y = compute_per_foot_cop_y(0.1, 2000, 0.1, 2000)
        self.assertAlmostEqual(left_y, -hl, places=0)
        self.assertAlmostEqual(right_y, -hl, places=0)

    def test_left_foot_front_heavy(self):
        """Left foot 75% front, right foot 50/50."""
        left_y, right_y = compute_per_foot_cop_y(1500, 500, 1000, 1000)
        hl = BOARD_LENGTH / 2
        expected_left = hl * (1500 - 500) / 2000  # = hl * 0.5
        self.assertAlmostEqual(left_y, expected_left)
        self.assertAlmostEqual(right_y, 0.0)

    def test_right_foot_back_heavy(self):
        """Right foot 80% back, left foot 50/50."""
        left_y, right_y = compute_per_foot_cop_y(1000, 1000, 400, 1600)
        hl = BOARD_LENGTH / 2
        expected_right = hl * (400 - 1600) / 2000  # = hl * -0.6
        self.assertAlmostEqual(left_y, 0.0)
        self.assertAlmostEqual(right_y, expected_right)

    def test_zero_load_returns_zero(self):
        """Zero load on a foot returns 0 (guard against division by zero)."""
        left_y, right_y = compute_per_foot_cop_y(0, 0, 1000, 1000)
        self.assertAlmostEqual(left_y, 0.0)
        self.assertAlmostEqual(right_y, 0.0)

    def test_asymmetric_feet(self):
        """Different loads on each foot produce independent CoP_y values."""
        # Left foot: mostly front. Right foot: mostly back.
        left_y, right_y = compute_per_foot_cop_y(1800, 200, 200, 1800)
        hl = BOARD_LENGTH / 2
        expected_left = hl * (1800 - 200) / 2000  # positive (front)
        expected_right = hl * (200 - 1800) / 2000  # negative (back)
        self.assertAlmostEqual(left_y, expected_left)
        self.assertAlmostEqual(right_y, expected_right)


if __name__ == "__main__":
    unittest.main()
