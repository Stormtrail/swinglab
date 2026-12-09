"""Tests for SkeletonView angle display."""

from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass

import pytest

from wbb_golf.ui.skeleton_view import _SKELETON_JOINT_INDICES


@dataclass
class FakeLandmark:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    visibility: float = 1.0


def _make_landmarks(n: int = 33) -> list[FakeLandmark]:
    """Create landmarks with key joints at known positions."""
    lms = [FakeLandmark(x=0.5, y=0.5) for _ in range(n)]
    lms[11] = FakeLandmark(x=0.3, y=0.4)   # left shoulder
    lms[12] = FakeLandmark(x=0.6, y=0.4)   # right shoulder
    lms[13] = FakeLandmark(x=0.2, y=0.6)   # left elbow
    lms[14] = FakeLandmark(x=0.7, y=0.6)   # right elbow
    lms[15] = FakeLandmark(x=0.15, y=0.75) # left wrist
    lms[16] = FakeLandmark(x=0.75, y=0.75) # right wrist
    lms[19] = FakeLandmark(x=0.12, y=0.85) # left index
    lms[20] = FakeLandmark(x=0.78, y=0.85) # right index
    lms[23] = FakeLandmark(x=0.35, y=0.7)  # left hip
    lms[24] = FakeLandmark(x=0.55, y=0.7)  # right hip
    lms[25] = FakeLandmark(x=0.35, y=0.85) # left knee
    lms[26] = FakeLandmark(x=0.55, y=0.85) # right knee
    lms[27] = FakeLandmark(x=0.35, y=0.95) # left ankle
    lms[28] = FakeLandmark(x=0.55, y=0.95) # right ankle
    lms[31] = FakeLandmark(x=0.33, y=0.98) # left foot
    lms[32] = FakeLandmark(x=0.57, y=0.98) # right foot
    return lms


class TestSkeletonJointIndices:
    def test_includes_skeleton_joints(self):
        """All joints in _CONNECTIONS should be in the set."""
        assert 11 in _SKELETON_JOINT_INDICES  # left shoulder
        assert 12 in _SKELETON_JOINT_INDICES  # right shoulder
        assert 23 in _SKELETON_JOINT_INDICES  # left hip
        assert 24 in _SKELETON_JOINT_INDICES  # right hip
        assert 31 in _SKELETON_JOINT_INDICES  # left foot
        assert 32 in _SKELETON_JOINT_INDICES  # right foot

    def test_excludes_face_joints(self):
        """Face landmarks (0-10) should not be in skeleton joints."""
        for i in range(11):
            assert i not in _SKELETON_JOINT_INDICES


# Widget tests (require a display / QApplication)
# Windows and Qt offscreen both support these widget-only tests without X11.
_DISPLAY_AVAILABLE = (
    "DISPLAY" in os.environ or sys.platform in ("win32", "darwin")
    or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
)


@pytest.fixture
def skeleton_view():
    """Create a SkeletonView widget for testing (no qtbot needed)."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    from wbb_golf.ui.skeleton_view import SkeletonView
    view = SkeletonView()
    view.resize(400, 600)
    yield view
    view.close()


@pytest.mark.skipif(not _DISPLAY_AVAILABLE, reason="No display")
class TestSkeletonViewUpdatePose:
    def test_update_pose_sets_landmarks(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)
        assert skeleton_view._landmarks is lms

    def test_update_pose_stores_pose_result(self, skeleton_view):
        lms = _make_landmarks()
        result = object()
        skeleton_view.update_pose(lms, pose_result=result)
        assert skeleton_view._pose_result is result

    def test_update_pose_replaces_landmarks(self, skeleton_view):
        lms1 = _make_landmarks()
        lms2 = _make_landmarks()
        skeleton_view.update_pose(lms1)
        skeleton_view.update_pose(lms2)
        assert skeleton_view._landmarks is lms2

    def test_update_pose_none_result_clears(self, skeleton_view):
        lms = _make_landmarks()
        result = object()
        skeleton_view.update_pose(lms, pose_result=result)
        skeleton_view.update_pose(lms, pose_result=None)
        assert skeleton_view._pose_result is None


class TestThreePointAngle:
    """Test the angle computation helper used by PoseProcessor."""

    def test_right_angle(self):
        from wbb_golf.camera.pose_processor import _three_point_angle

        @dataclass
        class Pt:
            x: float; y: float; z: float

        a = Pt(1, 0, 0)
        b = Pt(0, 0, 0)
        c = Pt(0, 1, 0)
        angle = _three_point_angle(a, b, c)
        assert angle is not None
        assert abs(angle - 90.0) < 0.01

    def test_straight_angle(self):
        from wbb_golf.camera.pose_processor import _three_point_angle

        @dataclass
        class Pt:
            x: float; y: float; z: float

        a = Pt(-1, 0, 0)
        b = Pt(0, 0, 0)
        c = Pt(1, 0, 0)
        angle = _three_point_angle(a, b, c)
        assert angle is not None
        assert abs(angle - 180.0) < 0.01

    def test_zero_length_returns_none(self):
        from wbb_golf.camera.pose_processor import _three_point_angle

        @dataclass
        class Pt:
            x: float; y: float; z: float

        a = Pt(0, 0, 0)
        b = Pt(0, 0, 0)
        c = Pt(1, 0, 0)
        assert _three_point_angle(a, b, c) is None


class TestPoseProcessorLimbAngles:
    """Verify that PoseProcessor computes elbow/wrist angles."""

    def test_elbow_angles_populated(self):
        from wbb_golf.camera.pose_processor import PoseProcessor

        @dataclass
        class WL:
            x: float; y: float; z: float; visibility: float = 1.0

        # Build minimal 33-landmark world-landmark list
        wl = [WL(0, 0, 0) for _ in range(33)]
        # Shoulders
        wl[11] = WL(-0.2, -0.3, 0)  # left shoulder
        wl[12] = WL(0.2, -0.3, 0)   # right shoulder
        # Elbows
        wl[13] = WL(-0.3, 0, 0)     # left elbow
        wl[14] = WL(0.3, 0, 0)      # right elbow
        # Wrists
        wl[15] = WL(-0.3, 0.3, 0)   # left wrist
        wl[16] = WL(0.3, 0.3, 0)    # right wrist
        # Index fingers
        wl[19] = WL(-0.3, 0.5, 0)   # left index
        wl[20] = WL(0.3, 0.5, 0)    # right index
        # Hips (needed for base computation)
        wl[23] = WL(-0.1, 0.1, 0)
        wl[24] = WL(0.1, 0.1, 0)

        @dataclass
        class PoseFrame:
            world_landmarks: list
            timestamp: float = 0.0

        proc = PoseProcessor()
        result = proc.update(PoseFrame(world_landmarks=wl))
        assert result is not None
        assert result.left_elbow_angle_deg is not None
        assert result.right_elbow_angle_deg is not None
        assert result.left_wrist_angle_deg is not None
        assert result.right_wrist_angle_deg is not None
        # Elbow angles should be reasonable (not 0 or 360)
        assert 10 < result.left_elbow_angle_deg < 350
        assert 10 < result.right_elbow_angle_deg < 350
