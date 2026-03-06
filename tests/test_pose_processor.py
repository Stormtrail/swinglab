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


def _make_landmarks(lsh=(0, 0, 0), rsh=(0, 0, 0), lhip=(0, 0, 0), rhip=(0, 0, 0)):
    """Create a list of 33 fake landmarks with specified key positions."""
    lms = [FakeLandmark() for _ in range(33)]
    lms[LEFT_SHOULDER] = FakeLandmark(*lsh)
    lms[RIGHT_SHOULDER] = FakeLandmark(*rsh)
    lms[LEFT_HIP] = FakeLandmark(*lhip)
    lms[RIGHT_HIP] = FakeLandmark(*rhip)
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
