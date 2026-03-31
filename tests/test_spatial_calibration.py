"""Tests for wbb_golf.camera.spatial_calibration."""

import math

import pytest

from wbb_golf.camera.spatial_calibration import SpatialCalibration


def _make_cal(
    pa=(0.0, 0.0), pb=(1.0, 0.0),
    known_mm=1000.0, fw=1000, fh=1000,
) -> SpatialCalibration:
    return SpatialCalibration(
        point_a=pa, point_b=pb,
        known_distance_mm=known_mm,
        frame_width=fw, frame_height=fh,
    )


class TestReferencePixelDistance:
    def test_horizontal_full_width(self):
        cal = _make_cal(pa=(0.0, 0.5), pb=(1.0, 0.5), fw=1920, fh=1080)
        assert cal.reference_pixel_distance == pytest.approx(1920.0)

    def test_vertical_full_height(self):
        cal = _make_cal(pa=(0.5, 0.0), pb=(0.5, 1.0), fw=1920, fh=1080)
        assert cal.reference_pixel_distance == pytest.approx(1080.0)

    def test_diagonal(self):
        cal = _make_cal(pa=(0.0, 0.0), pb=(1.0, 1.0), fw=300, fh=400)
        expected = math.hypot(300, 400)  # 500
        assert cal.reference_pixel_distance == pytest.approx(expected)

    def test_identical_points(self):
        cal = _make_cal(pa=(0.5, 0.5), pb=(0.5, 0.5))
        assert cal.reference_pixel_distance == 0.0


class TestMmPerPixel:
    def test_basic_scale(self):
        # 1000 px reference = 1000 mm → 1 mm/px
        cal = _make_cal(pa=(0.0, 0.5), pb=(1.0, 0.5), known_mm=1000.0, fw=1000)
        assert cal.mm_per_pixel == pytest.approx(1.0)

    def test_half_frame(self):
        # Reference spans half the 1000 px width → 500 px = 2000 mm → 4 mm/px
        cal = _make_cal(pa=(0.25, 0.5), pb=(0.75, 0.5), known_mm=2000.0, fw=1000)
        assert cal.mm_per_pixel == pytest.approx(4.0)

    def test_zero_distance_returns_zero(self):
        cal = _make_cal(pa=(0.5, 0.5), pb=(0.5, 0.5), known_mm=1000.0)
        assert cal.mm_per_pixel == 0.0


class TestNormDistanceToMm:
    def test_full_width(self):
        cal = _make_cal(pa=(0.0, 0.5), pb=(1.0, 0.5), known_mm=1000.0, fw=1000)
        # Measure full width → should be 1000 mm
        result = cal.norm_distance_to_mm((0.0, 0.5), (1.0, 0.5))
        assert result == pytest.approx(1000.0)

    def test_half_width(self):
        cal = _make_cal(pa=(0.0, 0.5), pb=(1.0, 0.5), known_mm=1000.0, fw=1000)
        result = cal.norm_distance_to_mm((0.0, 0.5), (0.5, 0.5))
        assert result == pytest.approx(500.0)

    def test_diagonal_measurement(self):
        cal = _make_cal(pa=(0.0, 0.5), pb=(1.0, 0.5), known_mm=1000.0, fw=1000, fh=1000)
        # mm_per_pixel = 1.0, diagonal of full frame = hypot(1000, 1000) ≈ 1414.2
        result = cal.norm_distance_to_mm((0.0, 0.0), (1.0, 1.0))
        assert result == pytest.approx(math.hypot(1000, 1000))


class TestSerialization:
    def test_round_trip(self):
        cal = _make_cal(pa=(0.1, 0.2), pb=(0.8, 0.9), known_mm=1234.5, fw=1920, fh=1080)
        d = cal.to_dict()
        restored = SpatialCalibration.from_dict(d)
        assert restored.point_a == pytest.approx(cal.point_a)
        assert restored.point_b == pytest.approx(cal.point_b)
        assert restored.known_distance_mm == cal.known_distance_mm
        assert restored.frame_width == cal.frame_width
        assert restored.frame_height == cal.frame_height

    def test_dict_keys(self):
        cal = _make_cal()
        d = cal.to_dict()
        assert set(d.keys()) == {
            "point_a", "point_b", "known_distance_mm",
            "frame_width", "frame_height",
        }

    def test_from_dict_produces_tuples(self):
        d = {
            "point_a": [0.1, 0.2],
            "point_b": [0.3, 0.4],
            "known_distance_mm": 500.0,
            "frame_width": 640,
            "frame_height": 480,
        }
        cal = SpatialCalibration.from_dict(d)
        # from_dict converts lists to tuples
        assert isinstance(cal.point_a, tuple)
        assert isinstance(cal.point_b, tuple)


class TestScaleBarConsistency:
    """Verify that the calibration scale is consistent at different resolutions."""

    def test_same_physical_setup_different_resolution(self):
        # Same camera field of view, different resolutions.
        # Reference object spans 50% of frame width.
        cal_720 = _make_cal(pa=(0.25, 0.5), pb=(0.75, 0.5), known_mm=1000.0, fw=1280, fh=720)
        cal_1080 = _make_cal(pa=(0.25, 0.5), pb=(0.75, 0.5), known_mm=1000.0, fw=1920, fh=1080)

        # Measuring the same 50% span at each resolution should give 1000 mm
        assert cal_720.norm_distance_to_mm((0.25, 0.5), (0.75, 0.5)) == pytest.approx(1000.0)
        assert cal_1080.norm_distance_to_mm((0.25, 0.5), (0.75, 0.5)) == pytest.approx(1000.0)
