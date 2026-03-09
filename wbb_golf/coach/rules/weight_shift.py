"""Weight shift fault detection rules."""

from __future__ import annotations

from ..data_types import SwingSnapshot, Fault


def check_reverse_pivot(snapshot: SwingSnapshot) -> Fault | None:
    """Detect reverse pivot — weight stays on lead foot during backswing.

    A proper backswing should load 56-65% onto the trail foot.
    Below 52% indicates a reverse pivot.
    """
    peak_right = snapshot.peak_pct_right_backswing
    if peak_right is None:
        return None

    if peak_right >= 52.0:
        return None

    # Severity: 52% = mild, 50% = moderate, <48% = severe
    severity = min(1.0, max(0.3, (52.0 - peak_right) / 10.0))

    return Fault(
        id="reverse_pivot",
        name="Reverse Pivot",
        severity=severity,
        description=(
            f"Weight only reached {peak_right:.0f}% on trail foot at the top of "
            f"your backswing. Should be 56-65%."
        ),
        evidence={"peak_pct_right_backswing": peak_right},
        suggestion=(
            "Focus on loading into your trail hip during the backswing. "
            "Drill: Place a ball under the outside of your trail foot and "
            "feel pressure there at the top."
        ),
    )


def check_late_weight_shift(snapshot: SwingSnapshot) -> Fault | None:
    """Detect late weight shift — weight still on trail foot at impact.

    At impact, 65-80% of weight should be on the lead foot.
    Below 60% indicates hanging back.
    """
    pct_left = snapshot.pct_left_at_impact
    if pct_left is None:
        return None

    if pct_left >= 60.0:
        return None

    severity = min(1.0, max(0.3, (60.0 - pct_left) / 15.0))

    return Fault(
        id="late_weight_shift",
        name="Late Weight Shift",
        severity=severity,
        description=(
            f"Only {pct_left:.0f}% weight on lead foot at impact. "
            f"Tour average is 75-80%."
        ),
        evidence={"pct_left_at_impact": pct_left},
        suggestion=(
            "Start your downswing by pressing into your lead foot. "
            "Drill: Step drill — lift your lead foot during backswing, "
            "step it down to start the downswing."
        ),
    )


def check_weight_shift_timing(snapshot: SwingSnapshot) -> Fault | None:
    """Check if transition is too slow.

    The transition from backswing to downswing should be quick (~0.1-0.3s).
    A slow transition (>0.4s) loses stored energy.
    """
    duration = snapshot.transition_duration
    if duration is None:
        return None

    if duration <= 0.4:
        return None

    severity = min(1.0, max(0.2, (duration - 0.4) / 0.5))

    return Fault(
        id="slow_transition",
        name="Slow Transition",
        severity=severity,
        description=(
            f"Transition took {duration:.2f}s — tour average is 0.1-0.2s. "
            f"A slow transition bleeds power."
        ),
        evidence={"transition_duration": duration},
        suggestion=(
            "Think of the transition as a 'bump' — your hips should start "
            "moving toward the target while your arms are still going back. "
            "Drill: Pump drill with 3-count tempo."
        ),
    )
