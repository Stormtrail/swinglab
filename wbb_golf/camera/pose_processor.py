"""Golf-specific pose angle calculations from MediaPipe landmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass

from wbb_golf.camera.com_estimator import CoMEstimator


# MediaPipe Pose landmark indices
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_HIP = 23
RIGHT_HIP = 24


@dataclass
class GolfPoseResult:
    """Computed golf-relevant angles from a single pose frame."""

    hip_rotation_deg: float  # atan2(dz, dx) of hip line in XZ plane
    shoulder_rotation_deg: float  # same for shoulders
    x_factor_deg: float  # shoulder_rot - hip_rot
    spine_angle_deg: float  # tilt of mid-hip -> mid-shoulder from vertical
    timestamp: float
    has_landmarks: bool = True
    com_x: float | None = None  # world meters, left-right
    com_y: float | None = None  # world meters, vertical
    com_z: float | None = None  # world meters, depth
    com_sway_mm: float | None = None  # CoM X relative to mid-hip X, in mm


class PoseProcessor:
    """Computes golf pose angles from MediaPipe world landmarks.

    Follows the project's ``update()`` / ``reset()`` pattern.
    """

    def __init__(self) -> None:
        self._prev_result: GolfPoseResult | None = None
        self._com = CoMEstimator()

    def update(self, pose_frame) -> GolfPoseResult | None:
        """Process a PoseFrame and return golf angles, or None if no pose."""
        wl = pose_frame.world_landmarks
        if wl is None:
            return self._prev_result

        try:
            lsh = wl[LEFT_SHOULDER]
            rsh = wl[RIGHT_SHOULDER]
            lhip = wl[LEFT_HIP]
            rhip = wl[RIGHT_HIP]
        except (IndexError, TypeError):
            return self._prev_result

        # Hip rotation: angle of hip line in the XZ plane
        hip_rot = math.degrees(math.atan2(rhip.z - lhip.z, rhip.x - lhip.x))

        # Shoulder rotation: angle of shoulder line in the XZ plane
        shoulder_rot = math.degrees(math.atan2(rsh.z - lsh.z, rsh.x - lsh.x))

        # X-factor: separation between upper and lower body
        x_factor = shoulder_rot - hip_rot

        # Spine angle: tilt of mid-hip -> mid-shoulder from vertical (Y-axis)
        mid_hip_x = (lhip.x + rhip.x) / 2
        mid_hip_y = (lhip.y + rhip.y) / 2
        mid_sh_x = (lsh.x + rsh.x) / 2
        mid_sh_y = (lsh.y + rsh.y) / 2

        dx = mid_sh_x - mid_hip_x
        dy = mid_sh_y - mid_hip_y
        # MediaPipe Y points downward, so spine going up means dy < 0
        # Angle from vertical: 0 = perfectly upright
        spine_angle = math.degrees(math.atan2(abs(dx), abs(dy)))

        result = GolfPoseResult(
            hip_rotation_deg=hip_rot,
            shoulder_rotation_deg=shoulder_rot,
            x_factor_deg=x_factor,
            spine_angle_deg=spine_angle,
            timestamp=pose_frame.timestamp,
        )

        com = self._com.estimate(wl)
        if com is not None:
            result.com_x = com.x
            result.com_y = com.y
            result.com_z = com.z
            result.com_sway_mm = (com.x - mid_hip_x) * 1000

        self._prev_result = result
        return result

    def reset(self) -> None:
        """Clear previous result."""
        self._prev_result = None
