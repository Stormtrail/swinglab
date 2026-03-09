"""Sway and slide fault detection (primarily force plate, enhanced with pose)."""

from __future__ import annotations

from ..data_types import SwingSnapshot, Fault


def check_sway(snapshot: SwingSnapshot) -> Fault | None:
    """Detect sway — excessive lateral movement during backswing.

    Sway is lateral body movement away from the target during the backswing,
    rather than rotational loading. Detected by checking if the CoM moves
    excessively off the trail hip.
    """
    com_sway = snapshot.com_sway_mm_peak
    if com_sway is None:
        return None

    # com_sway_mm is CoM X relative to mid-hip X. Positive = right (for RH golfer).
    # During backswing, some rightward sway is normal (10-20mm).
    # Excessive sway: > 30mm
    if abs(com_sway) <= 30.0:
        return None

    severity = min(1.0, max(0.2, (abs(com_sway) - 30.0) / 30.0))

    return Fault(
        id="sway",
        name="Sway",
        severity=severity,
        description=(
            f"Center of mass moved {abs(com_sway):.0f}mm laterally during "
            f"the backswing. Rotation should dominate over lateral movement."
        ),
        evidence={"com_sway_mm": com_sway},
        suggestion=(
            "Feel like you rotate around your trail hip, not slide onto it. "
            "Drill: Place a club or alignment stick against the outside of "
            "your trail foot — your hip should not push past it during "
            "the backswing."
        ),
    )


def check_slide(snapshot: SwingSnapshot) -> Fault | None:
    """Detect slide — excessive lateral movement toward target during downswing.

    Slide is when the hips move laterally toward the target instead of
    rotating. Some lateral shift is normal (the 'bump'), but excessive
    slide costs rotational speed.

    Detected from CoP: if the CoP moves far left during downswing
    before significant rotation occurs.
    """
    pct_left = snapshot.pct_left_at_impact
    if pct_left is None:
        return None

    # Over 85% on lead foot at impact suggests sliding instead of rotating
    if pct_left <= 85.0:
        return None

    severity = min(1.0, max(0.2, (pct_left - 85.0) / 10.0))

    return Fault(
        id="slide",
        name="Slide",
        severity=severity,
        description=(
            f"Weight was {pct_left:.0f}% on lead foot at impact. "
            f"This suggests lateral sliding rather than rotational clearing. "
            f"Ideal range: 70-80%."
        ),
        evidence={"pct_left_at_impact": pct_left},
        suggestion=(
            "Your hips need to rotate, not slide. "
            "Drill: Place a towel under your lead foot. If the towel "
            "slides, you are sliding. Focus on turning your belt buckle "
            "toward the target rather than bumping your hip."
        ),
    )
