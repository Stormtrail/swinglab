"""Pressure and ground force fault detection rules."""

from __future__ import annotations

from ..data_types import SwingSnapshot, Fault


def check_compression(snapshot: SwingSnapshot) -> Fault | None:
    """Check peak ground force during the swing.

    Tour players generate 1.2-1.8x bodyweight at peak.
    Below 1.1x means they are not using ground forces effectively.
    Above 2.0x suggests over-driving with legs.
    """
    if snapshot.compression is None:
        return None

    ratio = snapshot.compression.peak_force_ratio

    if 1.1 <= ratio <= 2.0:
        return None

    if ratio < 1.1:
        severity = min(1.0, max(0.2, (1.1 - ratio) / 0.3))
        return Fault(
            id="low_compression",
            name="Low Ground Force",
            severity=severity,
            description=(
                f"Peak force was only {ratio:.2f}x bodyweight. "
                f"Tour average is 1.3-1.5x. You are not using ground forces "
                f"to generate power."
            ),
            evidence={"peak_force_ratio": ratio},
            suggestion=(
                "Push into the ground harder during the downswing. "
                "Drill: Jump squats to develop ground force awareness, then "
                "feel that 'push' during the swing."
            ),
        )
    else:
        severity = min(1.0, max(0.2, (ratio - 2.0) / 0.5))
        return Fault(
            id="excessive_compression",
            name="Excessive Ground Force",
            severity=severity,
            description=(
                f"Peak force was {ratio:.2f}x bodyweight — above the "
                f"2.0x threshold. Excessive leg drive can cause inconsistency."
            ),
            evidence={"peak_force_ratio": ratio},
            suggestion=(
                "Focus on rotational speed rather than vertical push. "
                "The force should be a result of rotation, not a cause."
            ),
        )


def check_balance_at_finish(snapshot: SwingSnapshot) -> Fault | None:
    """Check balance at the finish of the swing.

    At follow-through, weight should be 80-95% on the lead foot.
    Poor finish balance indicates control issues.
    """
    if not snapshot.cop_samples:
        return None

    # Check last few samples (follow-through)
    follow_through_samples = [
        s for s in snapshot.cop_samples[-30:]  # last ~0.5s
    ]
    if len(follow_through_samples) < 5:
        return None

    avg_pct_left = sum(s.pct_left for s in follow_through_samples) / len(follow_through_samples)

    if avg_pct_left >= 75.0:
        return None

    severity = min(1.0, max(0.2, (75.0 - avg_pct_left) / 25.0))

    return Fault(
        id="poor_finish_balance",
        name="Poor Finish Balance",
        severity=severity,
        description=(
            f"Finish balance was only {avg_pct_left:.0f}% on lead foot. "
            f"A balanced finish should be 80-90% on the lead foot."
        ),
        evidence={"avg_pct_left_finish": avg_pct_left},
        suggestion=(
            "Hold your finish for 3 seconds after every swing. "
            "If you can't balance, your swing has sequencing issues. "
            "Drill: Practice swings at 70% speed, holding the finish."
        ),
    )


def check_pressure_sequence(snapshot: SwingSnapshot) -> Fault | None:
    """Check that ground force peaks in the correct sequence.

    The ideal sequence is:
    1. Load trail foot (backswing)
    2. Rapid shift to lead foot (transition)
    3. Peak compression (downswing)
    4. Settle on lead foot (follow-through)

    A common fault is peaking too early or too late.
    """
    if snapshot.compression is None or not snapshot.phase_transitions:
        return None

    # Find the downswing start and impact timestamps
    downswing_start = None
    impact_time = None
    for ts, phase_val in snapshot.phase_transitions:
        from ...processing.swing import SwingPhase
        if phase_val == SwingPhase.DOWNSWING:
            downswing_start = ts
        elif phase_val == SwingPhase.IMPACT:
            impact_time = ts

    if downswing_start is None or impact_time is None:
        return None

    peak_ts = snapshot.compression.timestamp
    downswing_duration = impact_time - downswing_start
    if downswing_duration <= 0:
        return None

    # Peak should occur in the last 60% of the downswing (closer to impact)
    peak_position = (peak_ts - downswing_start) / downswing_duration

    if 0.4 <= peak_position <= 1.1:
        return None

    if peak_position < 0.4:
        return Fault(
            id="early_peak_force",
            name="Early Peak Force",
            severity=0.5,
            description=(
                "Peak ground force occurred too early in the downswing. "
                "Force should peak closer to impact."
            ),
            evidence={"peak_position_pct": peak_position * 100},
            suggestion=(
                "Your legs are firing too early. Focus on a smooth "
                "transition and let the force build gradually. "
                "The peak should feel like it happens at the ball."
            ),
        )

    return None
