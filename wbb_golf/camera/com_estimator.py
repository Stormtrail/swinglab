"""Whole-body Center of Mass estimation via the segmental method (de Leva 1996).

Uses MediaPipe 33-landmark world coordinates to compute CoM from 14 body
segments, each with known mass fraction and CoM location along its length.
"""

from __future__ import annotations

from dataclasses import dataclass

# Segment definitions: (proximal, distal, mass_fraction, com_fraction_from_proximal)
# Proximal/distal are either an int (landmark index) or a tuple ("mid", i, j)
# meaning the midpoint of landmarks i and j.
SEGMENTS: list[tuple] = [
    # Head: mid-ears → nose
    (("mid", 7, 8), 0, 0.0694, 0.50),
    # Trunk: mid-shoulders → mid-hips
    (("mid", 11, 12), ("mid", 23, 24), 0.4346, 0.4486),
    # Upper arms
    (11, 13, 0.0271, 0.5772),  # Left
    (12, 14, 0.0271, 0.5772),  # Right
    # Forearms
    (13, 15, 0.0162, 0.4574),  # Left
    (14, 16, 0.0162, 0.4574),  # Right
    # Hands
    (15, 19, 0.0061, 0.79),  # Left
    (16, 20, 0.0061, 0.79),  # Right
    # Thighs
    (23, 25, 0.1416, 0.4095),  # Left
    (24, 26, 0.1416, 0.4095),  # Right
    # Shanks
    (25, 27, 0.0433, 0.4459),  # Left
    (26, 28, 0.0433, 0.4459),  # Right
    # Feet
    (27, 31, 0.0137, 0.4415),  # Left
    (28, 32, 0.0137, 0.4415),  # Right
]


@dataclass
class CoMResult:
    """Whole-body center of mass in world coordinates (meters)."""

    x: float  # left-right
    y: float  # vertical (MediaPipe Y points down)
    z: float  # depth


def _get_point(landmarks, spec):
    """Resolve a landmark spec to (x, y, z).

    *spec* is either an ``int`` index or ``("mid", i, j)`` for a midpoint.
    Returns ``None`` if any required landmark is out of range.
    """
    if isinstance(spec, tuple):
        _, i, j = spec
        if i >= len(landmarks) or j >= len(landmarks):
            return None
        a, b = landmarks[i], landmarks[j]
        return ((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2)
    # Plain int index
    if spec >= len(landmarks):
        return None
    lm = landmarks[spec]
    return (lm.x, lm.y, lm.z)


class CoMEstimator:
    """Computes whole-body CoM from MediaPipe world landmarks."""

    def estimate(self, world_landmarks) -> CoMResult | None:
        """Return the mass-weighted CoM, or ``None`` if landmarks are missing."""
        if world_landmarks is None or len(world_landmarks) < 33:
            return None

        total_mass = 0.0
        wx = wy = wz = 0.0

        for prox_spec, dist_spec, mass_frac, com_frac in SEGMENTS:
            prox = _get_point(world_landmarks, prox_spec)
            dist = _get_point(world_landmarks, dist_spec)
            if prox is None or dist is None:
                return None

            # Segment CoM = proximal + com_frac * (distal - proximal)
            seg_x = prox[0] + com_frac * (dist[0] - prox[0])
            seg_y = prox[1] + com_frac * (dist[1] - prox[1])
            seg_z = prox[2] + com_frac * (dist[2] - prox[2])

            wx += mass_frac * seg_x
            wy += mass_frac * seg_y
            wz += mass_frac * seg_z
            total_mass += mass_frac

        if total_mass == 0:
            return None

        return CoMResult(
            x=wx / total_mass,
            y=wy / total_mass,
            z=wz / total_mass,
        )
