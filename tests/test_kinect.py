"""Tests for Kinect v2 integration (no hardware required)."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from wbb_golf.camera.kinect_capture import (
    KinectFrame,
    KinectJoint,
    KINECT_JOINT_NAMES,
    kinect_joints_to_mediapipe_landmarks,
)
from wbb_golf.camera.kinect_pose_processor import KinectPoseProcessor
from wbb_golf.camera.kinect_manager import KinectExtrinsics


# ---- Helpers ----

def _make_joints(overrides: dict[int, dict] | None = None) -> list[KinectJoint]:
    """Create 25 default joints at origin, with optional overrides."""
    joints = [KinectJoint(x=0.0, y=0.0, z=0.0, confidence=1.0) for _ in range(25)]
    if overrides:
        for idx, attrs in overrides.items():
            for k, v in attrs.items():
                setattr(joints[idx], k, v)
    return joints


def _make_kinect_frame(joints=None, depth=None) -> KinectFrame:
    """Create a minimal KinectFrame for testing."""
    image = np.zeros((1080, 1920, 3), dtype=np.uint8)
    if depth is None:
        depth = np.zeros((424, 512), dtype=np.float32)
    return KinectFrame(
        image=image,
        depth=depth,
        timestamp=1.0,
        serial="TEST001",
        joints=joints,
    )


# ---- KinectJoint / KinectFrame ----

class TestKinectFrame:
    def test_frame_dimensions(self):
        kf = _make_kinect_frame()
        assert kf.width == 1920
        assert kf.height == 1080

    def test_joint_count(self):
        assert len(KINECT_JOINT_NAMES) == 25

    def test_frame_with_joints(self):
        joints = _make_joints()
        kf = _make_kinect_frame(joints=joints)
        assert kf.joints is not None
        assert len(kf.joints) == 25


# ---- Coordinate Conversion ----

class TestKinectToMediaPipe:
    def test_converts_25_joints_to_33_landmarks(self):
        joints = _make_joints()
        lm = kinect_joints_to_mediapipe_landmarks(joints)
        assert lm is not None
        assert len(lm) == 33

    def test_y_axis_flipped(self):
        """Kinect Y=up, MediaPipe Y=down."""
        joints = _make_joints({3: {"y": 1.5}})  # HEAD at y=1.5 (up)
        lm = kinect_joints_to_mediapipe_landmarks(joints)
        # HEAD → MP index 0 (nose)
        assert lm[0].y == pytest.approx(-1.5)

    def test_z_axis_flipped(self):
        """Kinect Z=forward, MediaPipe Z=toward camera (negative)."""
        joints = _make_joints({4: {"z": 2.0}})  # SHOULDER_LEFT at z=2.0
        lm = kinect_joints_to_mediapipe_landmarks(joints)
        # SHOULDER_LEFT → MP index 11
        assert lm[11].z == pytest.approx(-2.0)

    def test_x_axis_preserved(self):
        joints = _make_joints({8: {"x": 0.3}})  # SHOULDER_RIGHT
        lm = kinect_joints_to_mediapipe_landmarks(joints)
        # SHOULDER_RIGHT → MP index 12
        assert lm[12].x == pytest.approx(0.3)

    def test_confidence_preserved(self):
        joints = _make_joints({12: {"confidence": 0.7}})  # HIP_LEFT
        lm = kinect_joints_to_mediapipe_landmarks(joints)
        assert lm[23].visibility == pytest.approx(0.7)

    def test_none_joints_returns_none(self):
        assert kinect_joints_to_mediapipe_landmarks(None) is None

    def test_too_few_joints_returns_none(self):
        assert kinect_joints_to_mediapipe_landmarks([KinectJoint(0, 0, 0)] * 10) is None


# ---- KinectPoseProcessor ----

class TestKinectPoseProcessor:
    def test_process_kinect_joints_straight_on(self):
        """Golfer facing camera: shoulders and hips parallel to X axis."""
        joints = _make_joints({
            4: {"x": -0.2, "y": 1.4, "z": 2.0},   # SHOULDER_LEFT
            8: {"x": 0.2, "y": 1.4, "z": 2.0},     # SHOULDER_RIGHT
            12: {"x": -0.15, "y": 0.9, "z": 2.0},   # HIP_LEFT
            16: {"x": 0.15, "y": 0.9, "z": 2.0},    # HIP_RIGHT
        })
        kf = _make_kinect_frame(joints=joints)
        proc = KinectPoseProcessor()
        result = proc.update(kf)

        assert result is not None
        assert result.has_landmarks
        # Facing camera straight → hip rotation ~0°
        assert abs(result.hip_rotation_deg) < 5
        # Shoulders parallel to hips → X-factor ~0°
        assert abs(result.x_factor_deg) < 5

    def test_process_kinect_joints_rotated(self):
        """Shoulders rotated relative to hips."""
        joints = _make_joints({
            # Hips: parallel to X axis at z=2.0
            12: {"x": -0.15, "y": 0.9, "z": 2.0},
            16: {"x": 0.15, "y": 0.9, "z": 2.0},
            # Shoulders: rotated ~45° (right shoulder closer to camera)
            4: {"x": -0.15, "y": 1.4, "z": 2.15},
            8: {"x": 0.15, "y": 1.4, "z": 1.85},
        })
        kf = _make_kinect_frame(joints=joints)
        proc = KinectPoseProcessor()
        result = proc.update(kf)

        assert result is not None
        # Hip rotation should be ~0°
        assert abs(result.hip_rotation_deg) < 5
        # Shoulder rotation should be significantly non-zero
        assert abs(result.shoulder_rotation_deg) > 20
        # X-factor should be non-zero
        assert abs(result.x_factor_deg) > 20

    def test_returns_previous_on_no_data(self):
        proc = KinectPoseProcessor()

        # First frame with joints
        joints = _make_joints({
            4: {"x": -0.2, "y": 1.4, "z": 2.0},
            8: {"x": 0.2, "y": 1.4, "z": 2.0},
            12: {"x": -0.15, "y": 0.9, "z": 2.0},
            16: {"x": 0.15, "y": 0.9, "z": 2.0},
        })
        kf1 = _make_kinect_frame(joints=joints)
        r1 = proc.update(kf1)
        assert r1 is not None

        # Second frame with no joints, no mediapipe → returns previous
        kf2 = _make_kinect_frame(joints=None)
        r2 = proc.update(kf2)
        assert r2 is r1

    def test_com_computed(self):
        """CoM should be available when joints are present."""
        joints = _make_joints({
            4: {"x": -0.2, "y": 1.4, "z": 2.0},
            8: {"x": 0.2, "y": 1.4, "z": 2.0},
            12: {"x": -0.15, "y": 0.9, "z": 2.0},
            16: {"x": 0.15, "y": 0.9, "z": 2.0},
            0: {"x": 0.0, "y": 0.8, "z": 2.0},    # SPINE_BASE
            1: {"x": 0.0, "y": 1.1, "z": 2.0},    # SPINE_MID
            3: {"x": 0.0, "y": 1.6, "z": 2.0},    # HEAD
            5: {"x": -0.3, "y": 1.2, "z": 2.0},   # ELBOW_LEFT
            6: {"x": -0.35, "y": 1.0, "z": 2.0},  # WRIST_LEFT
            7: {"x": -0.38, "y": 0.95, "z": 2.0}, # HAND_LEFT
            9: {"x": 0.3, "y": 1.2, "z": 2.0},    # ELBOW_RIGHT
            10: {"x": 0.35, "y": 1.0, "z": 2.0},  # WRIST_RIGHT
            11: {"x": 0.38, "y": 0.95, "z": 2.0}, # HAND_RIGHT
            13: {"x": -0.15, "y": 0.5, "z": 2.0}, # KNEE_LEFT
            14: {"x": -0.15, "y": 0.1, "z": 2.0}, # ANKLE_LEFT
            15: {"x": -0.15, "y": 0.0, "z": 2.05},# FOOT_LEFT
            17: {"x": 0.15, "y": 0.5, "z": 2.0},  # KNEE_RIGHT
            18: {"x": 0.15, "y": 0.1, "z": 2.0},  # ANKLE_RIGHT
            19: {"x": 0.15, "y": 0.0, "z": 2.05}, # FOOT_RIGHT
        })
        kf = _make_kinect_frame(joints=joints)
        proc = KinectPoseProcessor()
        result = proc.update(kf)

        assert result is not None
        # CoM should be roughly centered
        assert result.com_x is not None


# ---- Extrinsics ----

class TestKinectExtrinsics:
    def test_identity_transform(self):
        ext = KinectExtrinsics()
        x, y, z = ext.transform_point(1.0, 2.0, 3.0)
        assert x == pytest.approx(1.0)
        assert y == pytest.approx(2.0)
        assert z == pytest.approx(3.0)

    def test_translation_only(self):
        ext = KinectExtrinsics(translation=[1.0, 0.5, -0.5])
        x, y, z = ext.transform_point(0.0, 0.0, 0.0)
        assert x == pytest.approx(1.0)
        assert y == pytest.approx(0.5)
        assert z == pytest.approx(-0.5)

    def test_90_degree_rotation_y(self):
        """90° rotation around Y axis: X→Z, Z→-X."""
        ext = KinectExtrinsics(
            rotation=[[0, 0, 1], [0, 1, 0], [-1, 0, 0]],
            translation=[0, 0, 0],
        )
        x, y, z = ext.transform_point(1.0, 0.0, 0.0)
        assert x == pytest.approx(0.0, abs=1e-9)
        assert y == pytest.approx(0.0)
        assert z == pytest.approx(-1.0)

    def test_transform_joint(self):
        ext = KinectExtrinsics(translation=[0.5, 0.0, 0.0])
        joint = KinectJoint(x=1.0, y=2.0, z=3.0, confidence=0.9)
        tj = ext.transform_joint(joint)
        assert tj.x == pytest.approx(1.5)
        assert tj.y == pytest.approx(2.0)
        assert tj.z == pytest.approx(3.0)
        assert tj.confidence == pytest.approx(0.9)

    def test_round_trip_serialization(self):
        ext = KinectExtrinsics(
            rotation=[[0, 0, 1], [0, 1, 0], [-1, 0, 0]],
            translation=[1.5, -0.3, 2.1],
        )
        d = ext.to_dict()
        ext2 = KinectExtrinsics.from_dict(d)
        assert ext2.rotation == ext.rotation
        assert ext2.translation == ext.translation
