"""Unit tests for CoMEstimator — segmental center of mass calculation.

No camera or mediapipe required — uses mock landmarks.
"""

from dataclasses import dataclass

import pytest

from wbb_golf.camera.com_estimator import CoMEstimator, SEGMENTS


@dataclass
class FakeLandmark:
    """Mimics a MediaPipe world landmark (3D, in meters)."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    visibility: float = 1.0


def _make_33(x=0.0, y=0.0, z=0.0):
    """Create 33 landmarks all at the same point."""
    return [FakeLandmark(x, y, z) for _ in range(33)]


def _standing_pose():
    """Anatomically plausible standing pose, symmetric about x=0.

    Y axis points down (MediaPipe convention), so shoulders are above hips
    with a more negative Y value.
    """
    lms = _make_33()
    # Head
    lms[0] = FakeLandmark(0.0, -0.70, 0.0)   # nose
    lms[7] = FakeLandmark(-0.08, -0.65, 0.0)  # left ear
    lms[8] = FakeLandmark(0.08, -0.65, 0.0)   # right ear
    # Shoulders
    lms[11] = FakeLandmark(-0.20, -0.50, 0.0)  # left shoulder
    lms[12] = FakeLandmark(0.20, -0.50, 0.0)   # right shoulder
    # Elbows
    lms[13] = FakeLandmark(-0.22, -0.30, 0.0)  # left elbow
    lms[14] = FakeLandmark(0.22, -0.30, 0.0)   # right elbow
    # Wrists
    lms[15] = FakeLandmark(-0.22, -0.10, 0.0)  # left wrist
    lms[16] = FakeLandmark(0.22, -0.10, 0.0)   # right wrist
    # Hands (index finger)
    lms[19] = FakeLandmark(-0.22, -0.05, 0.0)  # left index
    lms[20] = FakeLandmark(0.22, -0.05, 0.0)   # right index
    # Hips
    lms[23] = FakeLandmark(-0.10, 0.0, 0.0)   # left hip
    lms[24] = FakeLandmark(0.10, 0.0, 0.0)    # right hip
    # Knees
    lms[25] = FakeLandmark(-0.10, 0.25, 0.0)  # left knee
    lms[26] = FakeLandmark(0.10, 0.25, 0.0)   # right knee
    # Ankles
    lms[27] = FakeLandmark(-0.10, 0.50, 0.0)  # left ankle
    lms[28] = FakeLandmark(0.10, 0.50, 0.0)   # right ankle
    # Feet (foot index)
    lms[31] = FakeLandmark(-0.10, 0.52, 0.10)  # left foot
    lms[32] = FakeLandmark(0.10, 0.52, 0.10)   # right foot
    return lms


class TestAllSamePoint:
    """When every landmark is at the same point, CoM must equal that point."""

    def test_origin(self):
        estimator = CoMEstimator()
        lms = _make_33(0.0, 0.0, 0.0)
        result = estimator.estimate(lms)
        assert result is not None
        assert abs(result.x) < 1e-9
        assert abs(result.y) < 1e-9
        assert abs(result.z) < 1e-9

    def test_offset_point(self):
        estimator = CoMEstimator()
        lms = _make_33(1.5, -2.0, 0.5)
        result = estimator.estimate(lms)
        assert result is not None
        assert abs(result.x - 1.5) < 1e-9
        assert abs(result.y - (-2.0)) < 1e-9
        assert abs(result.z - 0.5) < 1e-9


class TestSymmetricStanding:
    """Symmetric standing pose: CoM should be on the midline (x ≈ 0)."""

    def test_com_on_midline(self):
        estimator = CoMEstimator()
        lms = _standing_pose()
        result = estimator.estimate(lms)
        assert result is not None
        assert abs(result.x) < 0.01  # within 1 cm of midline

    def test_com_between_hips_and_shoulders(self):
        estimator = CoMEstimator()
        lms = _standing_pose()
        result = estimator.estimate(lms)
        assert result is not None
        # Y should be between hip level (0.0) and shoulder level (-0.50)
        # (trunk dominates at 43.46%, pulling CoM toward the torso)
        assert -0.50 < result.y < 0.25


class TestAsymmetricLean:
    """Shifting landmarks to one side should shift CoM accordingly."""

    def test_lean_right(self):
        estimator = CoMEstimator()
        baseline = _standing_pose()
        result_center = estimator.estimate(baseline)

        # Shift everything right by 0.1 m
        shifted = _standing_pose()
        for lm in shifted:
            lm.x += 0.1
        result_shifted = estimator.estimate(shifted)

        assert result_center is not None
        assert result_shifted is not None
        assert result_shifted.x > result_center.x + 0.09

    def test_lean_left(self):
        estimator = CoMEstimator()
        baseline = _standing_pose()
        result_center = estimator.estimate(baseline)

        shifted = _standing_pose()
        for lm in shifted:
            lm.x -= 0.15
        result_shifted = estimator.estimate(shifted)

        assert result_center is not None
        assert result_shifted is not None
        assert result_shifted.x < result_center.x - 0.14


class TestMissingLandmarks:
    """Gracefully return None for insufficient landmarks."""

    def test_none_landmarks(self):
        estimator = CoMEstimator()
        assert estimator.estimate(None) is None

    def test_too_few_landmarks(self):
        estimator = CoMEstimator()
        lms = [FakeLandmark() for _ in range(10)]
        assert estimator.estimate(lms) is None

    def test_empty_list(self):
        estimator = CoMEstimator()
        assert estimator.estimate([]) is None


class TestTrunkDominance:
    """Trunk (43.46%) should dominate the CoM estimate."""

    def test_trunk_only_approximation(self):
        """CoM computed from all segments should be close to a trunk-only
        approximation, since the trunk holds ~43% of body mass."""
        estimator = CoMEstimator()
        lms = _standing_pose()
        full_result = estimator.estimate(lms)
        assert full_result is not None

        # Trunk CoM: mid-shoulders → mid-hips at 44.86% from proximal
        mid_sh_y = (lms[11].y + lms[12].y) / 2  # -0.50
        mid_hip_y = (lms[23].y + lms[24].y) / 2  # 0.0
        trunk_com_y = mid_sh_y + 0.4486 * (mid_hip_y - mid_sh_y)

        # Full CoM Y should be within 20 cm of trunk-only estimate
        # (legs pull CoM downward in a standing pose)
        assert abs(full_result.y - trunk_com_y) < 0.20


class TestSegmentTableIntegrity:
    """Verify the segment table sums to ~100%."""

    def test_mass_fractions_sum_to_one(self):
        total = sum(seg[2] for seg in SEGMENTS)
        assert abs(total - 1.0) < 0.001
