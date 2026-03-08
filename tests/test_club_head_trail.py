"""Tests for club head trail extrapolation and store."""

from types import SimpleNamespace

import pytest

from wbb_golf.camera.annotations import (
    extrapolate_club_head,
    ClubHeadTrailStore,
    LEFT_WRIST, LEFT_HAND, RIGHT_WRIST, RIGHT_HAND,
)


# -- extrapolate_club_head ---------------------------------------------------

def test_extrapolate_straight_right():
    """Wrist at (0.3, 0.5), hand at (0.4, 0.5) → extends rightward."""
    x, y = extrapolate_club_head(0.3, 0.5, 0.4, 0.5, extension_factor=2.0)
    assert x == pytest.approx(0.6)
    assert y == pytest.approx(0.5)


def test_extrapolate_diagonal():
    x, y = extrapolate_club_head(0.2, 0.2, 0.3, 0.3, extension_factor=1.0)
    assert x == pytest.approx(0.4)
    assert y == pytest.approx(0.4)


def test_extrapolate_default_factor():
    """Default extension_factor is 2.5."""
    x, y = extrapolate_club_head(0.0, 0.0, 0.1, 0.0)
    assert x == pytest.approx(0.1 + 0.1 * 2.5)
    assert y == pytest.approx(0.0)


def test_extrapolate_zero_vector():
    """When wrist == hand, extrapolated point equals both."""
    x, y = extrapolate_club_head(0.5, 0.5, 0.5, 0.5)
    assert x == pytest.approx(0.5)
    assert y == pytest.approx(0.5)


# -- ClubHeadTrailStore ------------------------------------------------------

def _make_landmarks(overrides=None, count=33, default_vis=0.9):
    """Create a list of 33 landmarks with default positions and visibility."""
    lms = [SimpleNamespace(x=0.5, y=0.5, visibility=default_vis) for _ in range(count)]
    if overrides:
        for idx, attrs in overrides.items():
            for k, v in attrs.items():
                setattr(lms[idx], k, v)
    return lms


def test_store_push_both_hands():
    store = ClubHeadTrailStore(extension_factor=1.0)
    lms = _make_landmarks({
        LEFT_WRIST: {"x": 0.2, "y": 0.5},
        LEFT_HAND: {"x": 0.3, "y": 0.5},
        RIGHT_WRIST: {"x": 0.7, "y": 0.5},
        RIGHT_HAND: {"x": 0.8, "y": 0.5},
    })
    store.push_from_landmarks(lms)
    assert len(store.left_trail) == 1
    assert len(store.right_trail) == 1
    assert store.point_count == 2

    # Left: hand(0.3) + (0.3-0.2)*1.0 = 0.4
    assert store.left_trail[0][0] == pytest.approx(0.4)
    # Right: hand(0.8) + (0.8-0.7)*1.0 = 0.9
    assert store.right_trail[0][0] == pytest.approx(0.9)


def test_store_low_visibility_skipped():
    store = ClubHeadTrailStore()
    lms = _make_landmarks({
        LEFT_WRIST: {"visibility": 0.1},  # low vis → skip
        RIGHT_WRIST: {"visibility": 0.1},
    })
    store.push_from_landmarks(lms)
    assert store.point_count == 0


def test_store_clear():
    store = ClubHeadTrailStore()
    lms = _make_landmarks()
    store.push_from_landmarks(lms)
    assert store.point_count > 0
    store.clear()
    assert store.point_count == 0
    assert store.left_trail == []
    assert store.right_trail == []


def test_store_accumulates_across_frames():
    store = ClubHeadTrailStore()
    lms = _make_landmarks()
    store.push_from_landmarks(lms)
    store.push_from_landmarks(lms)
    store.push_from_landmarks(lms)
    assert len(store.left_trail) == 3
    assert len(store.right_trail) == 3


def test_store_none_landmarks():
    store = ClubHeadTrailStore()
    store.push_from_landmarks(None)
    assert store.point_count == 0


def test_store_too_few_landmarks():
    store = ClubHeadTrailStore()
    store.push_from_landmarks([SimpleNamespace(x=0.5, y=0.5, visibility=0.9)] * 10)
    assert store.point_count == 0


# -- Decay / max_points -------------------------------------------------------

def test_store_max_points_caps_trail():
    store = ClubHeadTrailStore(max_points=5)
    lms = _make_landmarks()
    for _ in range(10):
        store.push_from_landmarks(lms)
    assert len(store.left_trail) == 5
    assert len(store.right_trail) == 5


def test_store_max_points_keeps_newest():
    store = ClubHeadTrailStore(extension_factor=1.0, max_points=3)
    for i in range(5):
        lms = _make_landmarks({
            LEFT_WRIST: {"x": 0.0, "y": float(i) / 10},
            LEFT_HAND: {"x": 0.0, "y": float(i) / 10},
        })
        store.push_from_landmarks(lms)
    trail = store.left_trail
    assert len(trail) == 3
    # Oldest kept should be frame 2 (y=0.2), newest frame 4 (y=0.4)
    assert trail[0][1] == pytest.approx(0.2)
    assert trail[-1][1] == pytest.approx(0.4)


def test_store_max_points_setter():
    store = ClubHeadTrailStore(max_points=100)
    lms = _make_landmarks()
    for _ in range(50):
        store.push_from_landmarks(lms)
    assert len(store.left_trail) == 50
    # Shrink max — should trim immediately
    store.max_points = 10
    assert len(store.left_trail) == 10
    assert len(store.right_trail) == 10


def test_store_default_max_points():
    store = ClubHeadTrailStore()
    assert store.max_points == 90
