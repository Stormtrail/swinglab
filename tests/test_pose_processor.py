"""Unit tests for PoseProcessor angle calculations.

No camera or mediapipe required — uses mock landmarks.
"""

import math
from dataclasses import dataclass
from unittest.mock import MagicMock

import pytest

from wbb_golf.camera.pose_processor import (
    PoseProcessor,
    GolfPoseResult,
    LEFT_SHOULDER,
    RIGHT_SHOULDER,
    LEFT_ELBOW,
    RIGHT_ELBOW,
    LEFT_HIP,
    RIGHT_HIP,
)


@dataclass
class FakeLandmark:
    """Mimics a MediaPipe world landmark."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    visibility: float = 1.0


def _make_frame(world_landmarks=None, timestamp=0.0):
    """Create a minimal object that looks like a PoseFrame."""
    frame = MagicMock()
    frame.world_landmarks = world_landmarks
    frame.timestamp = timestamp
    return frame


def _make_landmarks(lsh=(0, 0, 0), rsh=(0, 0, 0), lhip=(0, 0, 0), rhip=(0, 0, 0),
                    lkn=(0, 0, 0), rkn=(0, 0, 0), lan=(0, 0, 0), ran=(0, 0, 0),
                    lel=(0, 0, 0), rel=(0, 0, 0)):
    """Create a list of 33 fake landmarks with specified key positions."""
    from wbb_golf.camera.pose_processor import (
        LEFT_KNEE, RIGHT_KNEE, LEFT_ANKLE, RIGHT_ANKLE,
    )
    lms = [FakeLandmark() for _ in range(33)]
    lms[LEFT_SHOULDER] = FakeLandmark(*lsh)
    lms[RIGHT_SHOULDER] = FakeLandmark(*rsh)
    lms[LEFT_HIP] = FakeLandmark(*lhip)
    lms[RIGHT_HIP] = FakeLandmark(*rhip)
    lms[LEFT_KNEE] = FakeLandmark(*lkn)
    lms[RIGHT_KNEE] = FakeLandmark(*rkn)
    lms[LEFT_ANKLE] = FakeLandmark(*lan)
    lms[RIGHT_ANKLE] = FakeLandmark(*ran)
    lms[LEFT_ELBOW] = FakeLandmark(*lel)
    lms[RIGHT_ELBOW] = FakeLandmark(*rel)
    return lms


class TestPoseProcessorNoLandmarks:
    def test_no_landmarks_returns_none(self):
        proc = PoseProcessor()
        frame = _make_frame(world_landmarks=None)
        result = proc.update(frame)
        assert result is None

    def test_empty_landmarks_returns_none(self):
        proc = PoseProcessor()
        frame = _make_frame(world_landmarks=[])
        result = proc.update(frame)
        assert result is None


class TestPoseProcessorFacingCamera:
    """When facing the camera head-on, Z diff between left/right is ~0."""

    def test_zero_rotation_facing_camera(self):
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.4, 0.0),
            rsh=(0.2, -0.4, 0.0),
            lhip=(-0.1, 0.0, 0.0),
            rhip=(0.1, 0.0, 0.0),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        assert abs(result.hip_rotation_deg) < 1.0
        assert abs(result.shoulder_rotation_deg) < 1.0
        assert abs(result.x_factor_deg) < 1.0


class TestPoseProcessorRotation:
    def test_rotated_hips_positive(self):
        """Right hip further from camera (positive Z) → positive rotation."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.4, 0.0),
            rsh=(0.2, -0.4, 0.0),
            lhip=(-0.1, 0.0, -0.1),
            rhip=(0.1, 0.0, 0.1),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        assert result.hip_rotation_deg > 0

    def test_rotated_hips_negative(self):
        """Right hip closer to camera (negative Z) → negative rotation."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.4, 0.0),
            rsh=(0.2, -0.4, 0.0),
            lhip=(-0.1, 0.0, 0.1),
            rhip=(0.1, 0.0, -0.1),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        assert result.hip_rotation_deg < 0


class TestXFactor:
    def test_x_factor_is_difference(self):
        """X-factor = shoulder_rot - hip_rot."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.4, -0.15),
            rsh=(0.2, -0.4, 0.15),
            lhip=(-0.1, 0.0, -0.05),
            rhip=(0.1, 0.0, 0.05),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        expected = result.shoulder_rotation_deg - result.hip_rotation_deg
        assert abs(result.x_factor_deg - expected) < 0.01

    def test_x_factor_zero_when_aligned(self):
        """No separation when shoulders and hips are rotated the same."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.4, -0.1),
            rsh=(0.2, -0.4, 0.1),
            lhip=(-0.1, 0.0, -0.05),
            rhip=(0.1, 0.0, 0.05),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        # Both lines have the same dx/dz ratio → same angle → x_factor ≈ 0
        assert abs(result.x_factor_deg) < 1.0


class TestSpineAngle:
    def test_upright_spine(self):
        """Spine perfectly vertical → angle near 0."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0.0),
            rsh=(0.2, -0.5, 0.0),
            lhip=(-0.1, 0.0, 0.0),
            rhip=(0.1, 0.0, 0.0),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        assert result.spine_angle_deg < 5.0

    def test_tilted_spine(self):
        """Spine tilted to the side → larger angle."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.3, 0.0),
            rsh=(0.4, -0.3, 0.0),  # shoulders shifted right
            lhip=(-0.1, 0.0, 0.0),
            rhip=(0.1, 0.0, 0.0),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        result = proc.update(frame)
        assert result is not None
        assert result.spine_angle_deg > 10.0


class TestReset:
    def test_reset_clears_state(self):
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.4, 0.0),
            rsh=(0.2, -0.4, 0.0),
            lhip=(-0.1, 0.0, 0.0),
            rhip=(0.1, 0.0, 0.0),
        )
        frame = _make_frame(world_landmarks=lms, timestamp=1.0)
        proc.update(frame)
        proc.reset()
        # After reset, no-landmark frame returns None (no cached result)
        frame2 = _make_frame(world_landmarks=None, timestamp=2.0)
        assert proc.update(frame2) is None


class TestNewAngles:
    """Tests for knee flex, hip hinge, arm-torso, and spine-vs-vertical."""

    def test_knee_flex_straight_leg_is_180(self):
        """Hip, knee, ankle colinear on Y axis → straight leg → 180°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 1.0, 0), ran=(0.15, 1.0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_knee_flex_deg == pytest.approx(180.0, abs=0.5)
        assert result.right_knee_flex_deg == pytest.approx(180.0, abs=0.5)

    def test_knee_flex_90_degrees(self):
        """Knee bent at right angle: hip above knee, ankle forward of knee → 90°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 0.5, 0.5), ran=(0.15, 0.5, 0.5),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_knee_flex_deg == pytest.approx(90.0, abs=1.0)
        assert result.right_knee_flex_deg == pytest.approx(90.0, abs=1.0)

    def test_knee_flex_none_when_knee_ankle_are_origin(self):
        """Only shoulders/hips specified; knees/ankles default to (0,0,0).
        Hip != 0, so hip→knee has nonzero magnitude but knee→ankle has
        zero magnitude (both at origin) → _three_point_angle returns None."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_knee_flex_deg is None
        assert result.right_knee_flex_deg is None

    def test_hip_hinge_standing_straight_is_180(self):
        """Torso straight up, thighs straight down → 180°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 1.0, 0), ran=(0.15, 1.0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.hip_hinge_deg == pytest.approx(180.0, abs=0.5)

    def test_hip_hinge_folded_90_degrees(self):
        """Torso horizontal forward (mid_sh at Y=0, Z=0.5),
        thighs vertical (mid_knee below hips at Y=0.5) → 90°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, 0, 0.5), rsh=(0.2, 0, 0.5),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 1.0, 0), ran=(0.15, 1.0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.hip_hinge_deg == pytest.approx(90.0, abs=1.0)

    def test_arm_torso_arm_down_is_180(self):
        """Arms hanging straight down: shoulder→elbow points +Y (down),
        hip→shoulder points -Y (up) → antiparallel → 180°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lel=(-0.2, 0, 0), rel=(0.2, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_arm_torso_angle_deg == pytest.approx(180.0, abs=1.0)
        assert result.right_arm_torso_angle_deg == pytest.approx(180.0, abs=1.0)

    def test_arm_torso_arm_horizontal_is_90(self):
        """Arms straight out to the sides at shoulder height → 90°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lel=(-0.5, -0.5, 0), rel=(0.5, -0.5, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_arm_torso_angle_deg == pytest.approx(90.0, abs=1.0)
        assert result.right_arm_torso_angle_deg == pytest.approx(90.0, abs=1.0)

    def test_spine_vs_vertical_upright_is_0(self):
        """Torso vector purely along -Y (upright) → 0° from vertical."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.spine_angle_vs_vertical_deg == pytest.approx(0.0, abs=0.5)

    def test_spine_vs_vertical_45_degree_lean_is_45(self):
        """Torso at 45° forward lean: mid_sh - mid_hip = (0, -0.5, 0.5),
        angle vs (0,-1,0) = acos(0.5/sqrt(0.5)) = 45°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0.5), rsh=(0.2, -0.5, 0.5),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.spine_angle_vs_vertical_deg == pytest.approx(45.0, abs=1.0)

    def test_spine_vs_vertical_populated_with_only_torso_landmarks(self):
        """Even minimal landmarks populate this field (no knee/elbow needed)."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.spine_angle_vs_vertical_deg is not None


class TestAngleBetweenVectorsHelper:
    """Unit tests for the _angle_between_vectors helper."""

    def test_parallel_vectors_return_0(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((0, -1, 0), (0, -1, 0)) == pytest.approx(0.0, abs=0.01)

    def test_perpendicular_vectors_return_90(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((1, 0, 0), (0, 1, 0)) == pytest.approx(90.0, abs=0.01)

    def test_antiparallel_vectors_return_180(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((1, 0, 0), (-1, 0, 0)) == pytest.approx(180.0, abs=0.01)

    def test_zero_magnitude_vector_returns_none(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((0, 0, 0), (1, 1, 1)) is None
        assert _angle_between_vectors((1, 1, 1), (0, 0, 0)) is None
