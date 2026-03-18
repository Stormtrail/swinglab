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

    hip_rotation_deg: float  # atan2(dz, dx) of hip line in XZ plane (transverse)
    shoulder_rotation_deg: float  # same for shoulders
    x_factor_deg: float  # shoulder_rot - hip_rot
    spine_angle_deg: float  # forward bend of mid-hip→mid-shoulder (sagittal, YZ)
    timestamp: float
    has_landmarks: bool = True
    com_x: float | None = None  # world meters, left-right
    com_y: float | None = None  # world meters, vertical
    com_z: float | None = None  # world meters, depth
    com_sway_mm: float | None = None  # CoM X relative to mid-hip X, in mm

    # Torso (mid-hip → mid-shoulder) decomposed into planes
    torso_forward_bend_deg: float = 0.0  # sagittal plane (YZ): +ve = bowing forward
    torso_side_bend_deg: float = 0.0     # frontal plane (XY): +ve = tilting right

    # Pelvis tilt (left-hip vs right-hip height/depth difference)
    pelvis_forward_bend_deg: float = 0.0  # sagittal: avg hip Y vs Z tilt
    pelvis_side_bend_deg: float = 0.0     # frontal: left hip higher = negative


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

        # --- Rotation (transverse / XZ plane) ---

        # Hip rotation: angle of hip line in the XZ plane
        hip_rot = math.degrees(math.atan2(rhip.z - lhip.z, rhip.x - lhip.x))

        # Shoulder rotation: angle of shoulder line in the XZ plane
        shoulder_rot = math.degrees(math.atan2(rsh.z - lsh.z, rsh.x - lsh.x))

        # X-factor: separation between upper and lower body
        x_factor = shoulder_rot - hip_rot

        # --- Midpoints ---

        mid_hip_x = (lhip.x + rhip.x) / 2
        mid_hip_y = (lhip.y + rhip.y) / 2
        mid_hip_z = (lhip.z + rhip.z) / 2
        mid_sh_x = (lsh.x + rsh.x) / 2
        mid_sh_y = (lsh.y + rsh.y) / 2
        mid_sh_z = (lsh.z + rsh.z) / 2

        # Spine vector (mid-hip → mid-shoulder)
        # MediaPipe world coords: X = right, Y = down, Z = toward camera
        sx = mid_sh_x - mid_hip_x
        sy = mid_sh_y - mid_hip_y  # negative when standing (shoulders above hips)
        sz = mid_sh_z - mid_hip_z

        # --- Legacy spine_angle (kept for backward compat) ---
        spine_angle = math.degrees(math.atan2(abs(sx), abs(sy)))

        # --- Torso forward bend (sagittal plane: Y vs Z) ---
        # Project spine vector onto YZ plane.
        # 0° = upright, +ve = bowing forward (shoulders forward of hips).
        # MediaPipe Z points toward camera, so forward lean = negative dz.
        torso_forward = math.degrees(math.atan2(-sz, -sy)) if (sy != 0 or sz != 0) else 0.0

        # --- Torso side bend (frontal plane: X vs Y) ---
        # Project spine vector onto XY plane.
        # 0° = upright, +ve = tilting right (shoulders shifted right of hips).
        torso_side = math.degrees(math.atan2(sx, -sy)) if (sy != 0 or sx != 0) else 0.0

        # --- Pelvis forward bend (sagittal) ---
        # Average of left/right hip depth vs height.
        # Measures how much the pelvis is tilted forward/back.
        # Use the hip line midpoint-to-individual-hip vectors projected
        # onto sagittal plane via the hip-line normal.
        # Simpler approach: angle of the hip-pair centroid shift in YZ
        # relative to a vertical reference. We measure the tilt of the
        # line connecting the two hips projected onto sagittal (YZ).
        hip_dy = rhip.y - lhip.y
        hip_dz = rhip.z - lhip.z
        hip_dx = rhip.x - lhip.x

        # Pelvis forward tilt: how much the pelvis plane is tilted
        # forward. Approximate by measuring the Z-component of the
        # mid-hip→mid-shoulder vector relative to Y (already torso_forward).
        # For pelvis specifically, use the avg hip Z tilt relative to
        # spine base. Since we don't have a spine-base landmark, use
        # the angle of the hip line in the YZ plane as a proxy.
        pelvis_forward = math.degrees(math.atan2(-hip_dz, math.sqrt(hip_dx**2 + hip_dy**2))) if (hip_dx != 0 or hip_dy != 0 or hip_dz != 0) else 0.0

        # --- Pelvis side bend (frontal plane) ---
        # Tilt of hip line in the XY plane.
        # +ve = right hip lower than left (tilting right).
        # hip_dy > 0 means right hip is lower (Y points down in MediaPipe).
        pelvis_side = math.degrees(math.atan2(hip_dy, abs(hip_dx))) if (hip_dx != 0 or hip_dy != 0) else 0.0

        result = GolfPoseResult(
            hip_rotation_deg=hip_rot,
            shoulder_rotation_deg=shoulder_rot,
            x_factor_deg=x_factor,
            spine_angle_deg=spine_angle,
            timestamp=pose_frame.timestamp,
            torso_forward_bend_deg=torso_forward,
            torso_side_bend_deg=torso_side,
            pelvis_forward_bend_deg=pelvis_forward,
            pelvis_side_bend_deg=pelvis_side,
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
