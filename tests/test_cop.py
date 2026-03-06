"""Verify CoP math against known sensor values."""

import unittest

from wbb_golf.board.base import SensorReading, BOARD_WIDTH, BOARD_LENGTH
from wbb_golf.processing.cop import CoPCalculator


class TestCoPCalculator(unittest.TestCase):

    def setUp(self):
        self.calc = CoPCalculator()

    def _reading(self, tl, tr, bl, br):
        return SensorReading(tl, tr, bl, br, timestamp=0.0)

    def test_centered_load(self):
        """Equal load on all corners → CoP at (0, 0)."""
        sample = self.calc.compute(self._reading(1000, 1000, 1000, 1000))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.cop_x, 0.0, places=5)
        self.assertAlmostEqual(sample.cop_y, 0.0, places=5)
        self.assertAlmostEqual(sample.pct_left, 50.0)
        self.assertAlmostEqual(sample.pct_right, 50.0)
        self.assertAlmostEqual(sample.pct_front, 50.0)
        self.assertAlmostEqual(sample.pct_back, 50.0)
        # Per-foot: equal weight, 50/50 front/back each
        self.assertAlmostEqual(sample.left_kg, 20.0)
        self.assertAlmostEqual(sample.right_kg, 20.0)
        self.assertAlmostEqual(sample.left_pct_front, 50.0)
        self.assertAlmostEqual(sample.left_pct_back, 50.0)
        self.assertAlmostEqual(sample.right_pct_front, 50.0)
        self.assertAlmostEqual(sample.right_pct_back, 50.0)

    def test_all_right(self):
        """All weight on right side → CoP at +BOARD_WIDTH/2."""
        sample = self.calc.compute(self._reading(0, 1000, 0, 1000))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.cop_x, BOARD_WIDTH / 2, places=5)
        self.assertAlmostEqual(sample.cop_y, 0.0, places=5)
        # Left foot has no weight → 0 kg, 0% front/back
        self.assertAlmostEqual(sample.left_kg, 0.0)
        self.assertAlmostEqual(sample.left_pct_front, 0.0)
        self.assertAlmostEqual(sample.left_pct_back, 0.0)
        # Right foot: 20 kg, 50/50 front/back
        self.assertAlmostEqual(sample.right_kg, 20.0)
        self.assertAlmostEqual(sample.right_pct_front, 50.0)
        self.assertAlmostEqual(sample.right_pct_back, 50.0)

    def test_all_left(self):
        """All weight on left side → CoP at -BOARD_WIDTH/2."""
        sample = self.calc.compute(self._reading(1000, 0, 1000, 0))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.cop_x, -BOARD_WIDTH / 2, places=5)
        # Left foot: 20 kg, 50/50 front/back
        self.assertAlmostEqual(sample.left_kg, 20.0)
        self.assertAlmostEqual(sample.left_pct_front, 50.0)
        self.assertAlmostEqual(sample.left_pct_back, 50.0)
        # Right foot has no weight
        self.assertAlmostEqual(sample.right_kg, 0.0)
        self.assertAlmostEqual(sample.right_pct_front, 0.0)
        self.assertAlmostEqual(sample.right_pct_back, 0.0)

    def test_all_front(self):
        """All weight on front → CoP at +BOARD_LENGTH/2."""
        sample = self.calc.compute(self._reading(1000, 1000, 0, 0))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.cop_y, BOARD_LENGTH / 2, places=5)
        self.assertAlmostEqual(sample.cop_x, 0.0, places=5)

    def test_all_back(self):
        """All weight on back → CoP at -BOARD_LENGTH/2."""
        sample = self.calc.compute(self._reading(0, 0, 1000, 1000))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.cop_y, -BOARD_LENGTH / 2, places=5)

    def test_top_right_only(self):
        """All weight on top-right corner."""
        sample = self.calc.compute(self._reading(0, 1000, 0, 0))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.cop_x, BOARD_WIDTH / 2, places=5)
        self.assertAlmostEqual(sample.cop_y, BOARD_LENGTH / 2, places=5)
        # Right foot: all front, no back
        self.assertAlmostEqual(sample.right_kg, 10.0)
        self.assertAlmostEqual(sample.right_pct_front, 100.0)
        self.assertAlmostEqual(sample.right_pct_back, 0.0)

    def test_low_load_returns_none(self):
        """Below minimum threshold → None."""
        sample = self.calc.compute(self._reading(1, 1, 1, 1))
        self.assertIsNone(sample)

    def test_weight_distribution_asymmetric(self):
        """75% right, 25% left."""
        sample = self.calc.compute(self._reading(500, 1500, 500, 1500))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.pct_left, 25.0)
        self.assertAlmostEqual(sample.pct_right, 75.0)
        self.assertAlmostEqual(sample.pct_front, 50.0)
        self.assertAlmostEqual(sample.pct_back, 50.0)
        # CoP should be at half the max rightward position
        expected_x = (BOARD_WIDTH / 2) * 0.5
        self.assertAlmostEqual(sample.cop_x, expected_x, places=3)
        # Per-foot: left=10kg (50/50), right=30kg (50/50)
        self.assertAlmostEqual(sample.left_kg, 10.0)
        self.assertAlmostEqual(sample.right_kg, 30.0)
        self.assertAlmostEqual(sample.left_pct_front, 50.0)
        self.assertAlmostEqual(sample.right_pct_front, 50.0)

    def test_per_foot_front_back_asymmetric(self):
        """Left foot heel-heavy, right foot toe-heavy."""
        # TL=200, TR=800, BL=800, BR=200 → total=2000
        sample = self.calc.compute(self._reading(200, 800, 800, 200))
        self.assertIsNotNone(sample)
        # Left foot: TL+BL=1000 → 10kg, front=200/1000=20%, back=80%
        self.assertAlmostEqual(sample.left_kg, 10.0)
        self.assertAlmostEqual(sample.left_pct_front, 20.0)
        self.assertAlmostEqual(sample.left_pct_back, 80.0)
        # Right foot: TR+BR=1000 → 10kg, front=800/1000=80%, back=20%
        self.assertAlmostEqual(sample.right_kg, 10.0)
        self.assertAlmostEqual(sample.right_pct_front, 80.0)
        self.assertAlmostEqual(sample.right_pct_back, 20.0)

    def test_total_kg(self):
        """Total weight calculation: sum / 100."""
        sample = self.calc.compute(self._reading(2000, 2000, 2000, 2000))
        self.assertIsNotNone(sample)
        self.assertAlmostEqual(sample.total_kg, 80.0)


if __name__ == "__main__":
    unittest.main()
