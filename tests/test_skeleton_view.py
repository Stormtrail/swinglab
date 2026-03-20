"""Tests for SkeletonView per-joint manipulation."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from unittest.mock import MagicMock

import pytest

from wbb_golf.ui.skeleton_view import (
    MutableLandmark,
    _copy_landmarks,
    _SKELETON_JOINT_INDICES,
)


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
    lms[23] = FakeLandmark(x=0.35, y=0.7)  # left hip
    lms[24] = FakeLandmark(x=0.55, y=0.7)  # right hip
    lms[25] = FakeLandmark(x=0.35, y=0.85) # left knee
    lms[26] = FakeLandmark(x=0.55, y=0.85) # right knee
    lms[27] = FakeLandmark(x=0.35, y=0.95) # left ankle
    lms[28] = FakeLandmark(x=0.55, y=0.95) # right ankle
    lms[31] = FakeLandmark(x=0.33, y=0.98) # left foot
    lms[32] = FakeLandmark(x=0.57, y=0.98) # right foot
    return lms


class TestMutableLandmark:
    def test_from_landmark(self):
        lm = FakeLandmark(x=0.1, y=0.2, z=0.3, visibility=0.9)
        ml = MutableLandmark.from_landmark(lm)
        assert ml.x == 0.1
        assert ml.y == 0.2
        assert ml.z == 0.3
        assert ml.visibility == 0.9

    def test_from_landmark_no_z(self):
        """Landmark without z attribute defaults to 0."""
        lm = MagicMock(spec=["x", "y", "visibility"])
        lm.x = 0.5
        lm.y = 0.6
        lm.visibility = 1.0
        ml = MutableLandmark.from_landmark(lm)
        assert ml.z == 0.0

    def test_mutable(self):
        ml = MutableLandmark(x=0.1, y=0.2)
        ml.x = 0.9
        ml.y = 0.8
        assert ml.x == 0.9
        assert ml.y == 0.8


class TestCopyLandmarks:
    def test_deep_copy(self):
        lms = _make_landmarks()
        copies = _copy_landmarks(lms)
        assert len(copies) == len(lms)
        # Modifying copy doesn't affect original
        copies[11].x = 0.99
        assert lms[11].x == 0.3

    def test_preserves_values(self):
        lms = _make_landmarks()
        copies = _copy_landmarks(lms)
        assert copies[11].x == lms[11].x
        assert copies[12].y == lms[12].y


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
_DISPLAY_AVAILABLE = "DISPLAY" in __import__("os").environ or sys.platform == "darwin"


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
class TestSkeletonViewEditMode:
    def test_initial_state(self, skeleton_view):
        assert not skeleton_view.is_editing
        assert skeleton_view._hovered_joint is None
        assert skeleton_view._dragged_joint is None

    def test_update_pose_sets_landmarks(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)
        assert skeleton_view._landmarks is lms

    def test_update_pose_ignored_in_edit_mode(self, skeleton_view):
        lms1 = _make_landmarks()
        skeleton_view.update_pose(lms1)

        # Enter edit mode manually
        skeleton_view._edit_mode = True
        skeleton_view._edited_landmarks = _copy_landmarks(lms1)

        lms2 = _make_landmarks()
        skeleton_view.update_pose(lms2)
        # Should still have original landmarks
        assert skeleton_view._landmarks is lms1

    def test_exit_edit_mode(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)

        skeleton_view._edit_mode = True
        skeleton_view._edited_landmarks = _copy_landmarks(lms)

        skeleton_view.exit_edit_mode()

        assert not skeleton_view.is_editing
        assert skeleton_view._edited_landmarks is None
        assert skeleton_view._dragged_joint is None

    def test_exit_edit_mode_noop_when_not_editing(self, skeleton_view):
        skeleton_view.exit_edit_mode()  # should not crash
        assert not skeleton_view.is_editing

    def test_active_landmarks_returns_edited_in_edit_mode(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)

        edited = _copy_landmarks(lms)
        edited[11].x = 0.99
        skeleton_view._edit_mode = True
        skeleton_view._edited_landmarks = edited

        active = skeleton_view._active_landmarks()
        assert active[11].x == 0.99

    def test_active_landmarks_returns_live_when_not_editing(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)

        active = skeleton_view._active_landmarks()
        assert active is lms


@pytest.mark.skipif(not _DISPLAY_AVAILABLE, reason="No display")
class TestHitDetection:
    def test_hit_joint_returns_none_without_landmarks(self, skeleton_view):
        assert skeleton_view._hit_joint(100, 100) is None

    def test_hit_joint_finds_nearby_joint(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)
        w, h = skeleton_view.width(), skeleton_view.height()
        # left shoulder at (0.3, 0.4) -> pixel (120, 240) in 400x600
        hit = skeleton_view._hit_joint(0.3 * w, 0.4 * h)
        assert hit == 11

    def test_hit_joint_returns_none_far_from_joints(self, skeleton_view):
        lms = _make_landmarks()
        skeleton_view.update_pose(lms)
        hit = skeleton_view._hit_joint(0, 0)
        assert hit is None

    def test_hit_joint_ignores_low_visibility(self, skeleton_view):
        lms = _make_landmarks()
        lms[11].visibility = 0.1  # hide left shoulder
        skeleton_view.update_pose(lms)
        w, h = skeleton_view.width(), skeleton_view.height()
        hit = skeleton_view._hit_joint(0.3 * w, 0.4 * h)
        assert hit != 11

    def test_hit_joint_ignores_face_landmarks(self, skeleton_view):
        lms = _make_landmarks()
        lms[0] = FakeLandmark(x=0.5, y=0.1, visibility=1.0)
        skeleton_view.update_pose(lms)
        w, h = skeleton_view.width(), skeleton_view.height()
        hit = skeleton_view._hit_joint(0.5 * w, 0.1 * h)
        assert hit != 0
