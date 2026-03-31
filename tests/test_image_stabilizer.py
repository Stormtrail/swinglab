"""Tests for image stabilization from tracked body point (SHA-31)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from wbb_golf.camera.image_stabilizer import (
    ANCHOR_INDICES,
    ImageStabilizer,
    StabilizationAnchor,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _lm(x: float, y: float, vis: float = 0.9) -> SimpleNamespace:
    """Create a minimal landmark-like object."""
    return SimpleNamespace(x=x, y=y, visibility=vis)


def _make_landmarks(
    overrides: dict[int, tuple[float, ...]], *, n: int = 33,
) -> list[SimpleNamespace]:
    """Build a 33-element landmark list with specified overrides.

    Each override maps a landmark index to ``(x, y)`` or ``(x, y, vis)``.
    """
    lms = [_lm(0.5, 0.5, vis=0.0) for _ in range(n)]
    for idx, vals in overrides.items():
        x, y = vals[0], vals[1]
        vis = vals[2] if len(vals) > 2 else 0.9
        lms[idx] = _lm(x, y, vis)
    return lms


# ---------------------------------------------------------------------------
# Basic offset behaviour
# ---------------------------------------------------------------------------

class TestBasicOffset:
    def test_first_frame_returns_zero(self):
        stab = ImageStabilizer(smoothing=0.0)
        lms = _make_landmarks({23: (0.4, 0.5), 24: (0.6, 0.5)})
        dx, dy = stab.update(lms)
        assert dx == pytest.approx(0.0)
        assert dy == pytest.approx(0.0)

    def test_anchor_moves_right_gives_negative_dx(self):
        stab = ImageStabilizer(StabilizationAnchor.MID_HIP, smoothing=0.0)
        lms1 = _make_landmarks({23: (0.4, 0.5), 24: (0.6, 0.5)})
        stab.update(lms1)  # reference: cx=0.5

        lms2 = _make_landmarks({23: (0.5, 0.5), 24: (0.7, 0.5)})
        dx, dy = stab.update(lms2)  # cx=0.6, ref=0.5 → dx = -0.1
        assert dx == pytest.approx(-0.1)
        assert dy == pytest.approx(0.0)

    def test_anchor_moves_down_gives_negative_dy(self):
        stab = ImageStabilizer(StabilizationAnchor.MID_HIP, smoothing=0.0)
        lms1 = _make_landmarks({23: (0.5, 0.4), 24: (0.5, 0.4)})
        stab.update(lms1)  # ref_y = 0.4

        lms2 = _make_landmarks({23: (0.5, 0.6), 24: (0.5, 0.6)})
        dx, dy = stab.update(lms2)
        assert dx == pytest.approx(0.0)
        assert dy == pytest.approx(-0.2)


# ---------------------------------------------------------------------------
# Anchor types
# ---------------------------------------------------------------------------

class TestAnchors:
    def test_all_anchors_defined(self):
        for anchor in StabilizationAnchor:
            assert anchor in ANCHOR_INDICES

    def test_mid_shoulder_anchor(self):
        stab = ImageStabilizer(StabilizationAnchor.MID_SHOULDER, smoothing=0.0)
        lms1 = _make_landmarks({11: (0.3, 0.3), 12: (0.7, 0.3)})
        stab.update(lms1)  # ref cx=0.5, cy=0.3

        lms2 = _make_landmarks({11: (0.4, 0.3), 12: (0.8, 0.3)})
        dx, dy = stab.update(lms2)  # cx=0.6 → dx=-0.1
        assert dx == pytest.approx(-0.1)

    def test_nose_anchor(self):
        stab = ImageStabilizer(StabilizationAnchor.NOSE, smoothing=0.0)
        lms1 = _make_landmarks({0: (0.5, 0.2)})
        stab.update(lms1)

        lms2 = _make_landmarks({0: (0.5, 0.3)})
        dx, dy = stab.update(lms2)
        assert dx == pytest.approx(0.0)
        assert dy == pytest.approx(-0.1)

    def test_anchor_property(self):
        stab = ImageStabilizer(StabilizationAnchor.NOSE)
        assert stab.anchor == StabilizationAnchor.NOSE


# ---------------------------------------------------------------------------
# Hold-last-value
# ---------------------------------------------------------------------------

class TestHoldLastValue:
    def test_none_landmarks_holds_previous(self):
        stab = ImageStabilizer(smoothing=0.0)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)

        lms2 = _make_landmarks({23: (0.6, 0.5), 24: (0.6, 0.5)})
        dx1, dy1 = stab.update(lms2)

        # Now pass None — should hold previous offset
        dx2, dy2 = stab.update(None)
        assert dx2 == pytest.approx(dx1)
        assert dy2 == pytest.approx(dy1)

    def test_invisible_landmarks_holds_previous(self):
        stab = ImageStabilizer(smoothing=0.0)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)

        lms2 = _make_landmarks({23: (0.6, 0.5), 24: (0.6, 0.5)})
        dx1, _ = stab.update(lms2)

        # Both hips invisible → hold
        lms3 = _make_landmarks({23: (0.7, 0.5, 0.1), 24: (0.7, 0.5, 0.1)})
        dx2, _ = stab.update(lms3)
        assert dx2 == pytest.approx(dx1)


# ---------------------------------------------------------------------------
# Reset
# ---------------------------------------------------------------------------

class TestReset:
    def test_reset_clears_reference(self):
        stab = ImageStabilizer(smoothing=0.0)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)
        assert stab.has_reference is True

        stab.reset()
        assert stab.has_reference is False

    def test_reset_zeroes_offset(self):
        stab = ImageStabilizer(smoothing=0.0)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)
        lms2 = _make_landmarks({23: (0.6, 0.6), 24: (0.6, 0.6)})
        stab.update(lms2)

        stab.reset()
        # After reset, next frame becomes new reference → returns zero
        lms3 = _make_landmarks({23: (0.7, 0.7), 24: (0.7, 0.7)})
        dx, dy = stab.update(lms3)
        assert dx == pytest.approx(0.0)
        assert dy == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Smoothing (EMA)
# ---------------------------------------------------------------------------

class TestSmoothing:
    def test_no_smoothing_instant_follow(self):
        stab = ImageStabilizer(smoothing=0.0)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)

        lms2 = _make_landmarks({23: (0.6, 0.5), 24: (0.6, 0.5)})
        dx, _ = stab.update(lms2)
        assert dx == pytest.approx(-0.1)

    def test_smoothing_damps_offset(self):
        stab = ImageStabilizer(smoothing=0.5)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)

        lms2 = _make_landmarks({23: (0.6, 0.5), 24: (0.6, 0.5)})
        dx, _ = stab.update(lms2)
        # EMA: (1-0.5)*(-0.1) + 0.5*0.0 = -0.05
        assert dx == pytest.approx(-0.05)

    def test_smoothing_converges(self):
        stab = ImageStabilizer(smoothing=0.3)
        lms1 = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms1)

        # Hold the anchor at a constant offset for many frames
        lms2 = _make_landmarks({23: (0.6, 0.5), 24: (0.6, 0.5)})
        for _ in range(50):
            dx, _ = stab.update(lms2)

        # Should converge close to -0.1
        assert dx == pytest.approx(-0.1, abs=0.001)

    def test_smoothing_clamped(self):
        # smoothing > 0.99 should be clamped
        stab = ImageStabilizer(smoothing=1.5)
        assert stab._smoothing == pytest.approx(0.99)

        stab2 = ImageStabilizer(smoothing=-0.5)
        assert stab2._smoothing == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Partial visibility
# ---------------------------------------------------------------------------

class TestPartialVisibility:
    def test_one_hip_visible_uses_single_point(self):
        stab = ImageStabilizer(StabilizationAnchor.MID_HIP, smoothing=0.0)
        # Only left hip visible
        lms1 = _make_landmarks({23: (0.4, 0.5), 24: (0.6, 0.5, 0.1)})
        stab.update(lms1)  # ref = (0.4, 0.5) — only left hip

        lms2 = _make_landmarks({23: (0.5, 0.5), 24: (0.7, 0.5, 0.1)})
        dx, _ = stab.update(lms2)  # anchor = (0.5, 0.5) → dx = -0.1
        assert dx == pytest.approx(-0.1)


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

class TestProperties:
    def test_has_reference_initially_false(self):
        stab = ImageStabilizer()
        assert stab.has_reference is False

    def test_has_reference_true_after_first_frame(self):
        stab = ImageStabilizer()
        lms = _make_landmarks({23: (0.5, 0.5), 24: (0.5, 0.5)})
        stab.update(lms)
        assert stab.has_reference is True

    def test_anchor_default_mid_hip(self):
        stab = ImageStabilizer()
        assert stab.anchor == StabilizationAnchor.MID_HIP
