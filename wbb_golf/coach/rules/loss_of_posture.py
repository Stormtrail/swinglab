"""Loss of posture fault detection (requires pose data)."""

from __future__ import annotations

from ..data_types import SwingSnapshot, Fault


def check_loss_of_posture(snapshot: SwingSnapshot) -> Fault | None:
    """Detect loss of posture — spine angle changes excessively during swing.

    Loss of posture is when the spine angle changes more than 8 degrees
    from address through impact. This differs from early extension in that
    it can include any direction of change (standing up OR hunching over).

    TPI: right bridge with leg extension failure → 6x more likely.
    """
    addr = snapshot.spine_angle_at_address
    imp = snapshot.spine_angle_at_impact
    if addr is None or imp is None:
        return None

    change = abs(addr - imp)

    if change <= 8.0:
        return None

    severity = min(1.0, max(0.3, change / 20.0))

    direction = "standing up" if imp < addr else "hunching forward"

    return Fault(
        id="loss_of_posture",
        name="Loss of Posture",
        severity=severity,
        description=(
            f"Spine angle changed {change:.1f} degrees during the swing "
            f"({direction}). Should stay within 5 degrees of address position."
        ),
        evidence={
            "spine_at_address": addr,
            "spine_at_impact": imp,
            "change_deg": change,
        },
        suggestion=(
            "Keep your chest distance to the ball consistent. "
            "Drill: Practice in front of a mirror, checking that your "
            "head stays at the same height through impact. "
            "Core strength exercises (planks, bird-dogs) help maintain "
            "posture under rotational load."
        ),
    )
