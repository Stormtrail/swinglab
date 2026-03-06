"""Tests for bilinear interpolation used in HeatMapWidget."""

import unittest
import numpy as np


def bilinear_interpolate(bl: float, br: float, tl: float, tr: float,
                         u: float, v: float) -> float:
    """Replicate the bilinear interpolation from HeatMapWidget.

    u: 0=left, 1=right
    v: 0=bottom, 1=top
    P(u,v) = BL*(1-u)*(1-v) + BR*u*(1-v) + TL*(1-u)*v + TR*u*v
    """
    return bl * (1 - u) * (1 - v) + br * u * (1 - v) + tl * (1 - u) * v + tr * u * v


class TestBilinearInterpolation(unittest.TestCase):

    def test_bottom_left_corner(self):
        """At (0, 0) the value should equal BL."""
        self.assertAlmostEqual(bilinear_interpolate(100, 200, 300, 400, 0, 0), 100.0)

    def test_bottom_right_corner(self):
        """At (1, 0) the value should equal BR."""
        self.assertAlmostEqual(bilinear_interpolate(100, 200, 300, 400, 1, 0), 200.0)

    def test_top_left_corner(self):
        """At (0, 1) the value should equal TL."""
        self.assertAlmostEqual(bilinear_interpolate(100, 200, 300, 400, 0, 1), 300.0)

    def test_top_right_corner(self):
        """At (1, 1) the value should equal TR."""
        self.assertAlmostEqual(bilinear_interpolate(100, 200, 300, 400, 1, 1), 400.0)

    def test_center(self):
        """At (0.5, 0.5) the value should be the average of all 4 corners."""
        result = bilinear_interpolate(100, 200, 300, 400, 0.5, 0.5)
        expected = (100 + 200 + 300 + 400) / 4.0
        self.assertAlmostEqual(result, expected)

    def test_bottom_edge_midpoint(self):
        """At (0.5, 0) the value should be average of BL and BR."""
        result = bilinear_interpolate(100, 200, 300, 400, 0.5, 0)
        expected = (100 + 200) / 2.0
        self.assertAlmostEqual(result, expected)

    def test_top_edge_midpoint(self):
        """At (0.5, 1) the value should be average of TL and TR."""
        result = bilinear_interpolate(100, 200, 300, 400, 0.5, 1)
        expected = (300 + 400) / 2.0
        self.assertAlmostEqual(result, expected)

    def test_left_edge_midpoint(self):
        """At (0, 0.5) the value should be average of BL and TL."""
        result = bilinear_interpolate(100, 200, 300, 400, 0, 0.5)
        expected = (100 + 300) / 2.0
        self.assertAlmostEqual(result, expected)

    def test_right_edge_midpoint(self):
        """At (1, 0.5) the value should be average of BR and TR."""
        result = bilinear_interpolate(100, 200, 300, 400, 1, 0.5)
        expected = (200 + 400) / 2.0
        self.assertAlmostEqual(result, expected)

    def test_uniform_pressure(self):
        """When all corners have the same value, every point should be that value."""
        for u in [0, 0.25, 0.5, 0.75, 1.0]:
            for v in [0, 0.25, 0.5, 0.75, 1.0]:
                result = bilinear_interpolate(500, 500, 500, 500, u, v)
                self.assertAlmostEqual(result, 500.0)

    def test_grid_computation_matches_pointwise(self):
        """Verify the vectorized grid matches point-by-point computation."""
        bl, br, tl, tr = 100, 200, 300, 400
        grid_w, grid_h = 10, 6
        u_arr = np.linspace(0, 1, grid_w)
        v_arr = np.linspace(0, 1, grid_h)
        uu, vv = np.meshgrid(u_arr, v_arr)

        # Vectorized (same as HeatMapWidget)
        grid = bl * (1 - uu) * (1 - vv) + br * uu * (1 - vv) + tl * (1 - uu) * vv + tr * uu * vv

        # Check a few points
        for i in range(grid_h):
            for j in range(grid_w):
                expected = bilinear_interpolate(bl, br, tl, tr, u_arr[j], v_arr[i])
                self.assertAlmostEqual(grid[i, j], expected, places=6)


if __name__ == "__main__":
    unittest.main()
