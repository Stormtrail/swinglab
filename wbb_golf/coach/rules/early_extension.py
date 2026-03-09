"""Early extension fault detection (requires pose data)."""

from __future__ import annotations

from ..data_types import SwingSnapshot, Fault


def check_early_extension(snapshot: SwingSnapshot) -> Fault | None:
    """Detect early extension — standing up through impact.

    Early extension occurs when the spine angle decreases (golfer stands up)
    between address and impact. A change of >5 degrees is significant.

    TPI research: if the golfer fails the toe-touch test, they are 6x
    more likely to exhibit early extension.
    """
    addr = snapshot.spine_angle_at_address
    imp = snapshot.spine_angle_at_impact
    if addr is None or imp is None:
        return None

    change = addr - imp  # positive means standing up (spine got more vertical)

    if change <= 5.0:
        return None

    severity = min(1.0, max(0.3, change / 15.0))

    return Fault(
        id="early_extension",
        name="Early Extension",
        severity=severity,
        description=(
            f"Spine angle decreased {change:.1f} degrees from address to impact. "
            f"You are standing up through the ball."
        ),
        evidence={
            "spine_at_address": addr,
            "spine_at_impact": imp,
            "change_deg": change,
        },
        suggestion=(
            "Maintain your spine angle through impact. "
            "Drill: Place your glutes against a wall at address and keep "
            "contact through impact. If you lose contact, you are extending. "
            "Also work on hip mobility — tight hips are the #1 physical "
            "cause (TPI)."
        ),
    )
