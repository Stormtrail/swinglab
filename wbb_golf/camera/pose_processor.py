"""Golf-specific pose angle calculations from MediaPipe landmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass

from wbb_golf.camera.com_estimator import CoMEstimator
from wbb_golf.processing.pose_filter import PoseTrajectoryFilter


# MediaPipe Pose landmark indices
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_ELBOW = 13
RIGHT_ELBOW = 14
LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_INDEX = 19
RIGHT_INDEX = 20
LEFT_HIP = 23
RIGHT_HIP = 24
LEFT_KNEE = 25
RIGHT_KNEE = 26
LEFT_ANKLE = 27
RIGHT_ANKLE = 28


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

    # Limb joint angles (elbow flexion + wrist angle)
    left_elbow_angle_deg: float | None = None   # shoulder-elbow-wrist
    right_elbow_angle_deg: float | None = None
    left_wrist_angle_deg: float | None = None   # elbow-wrist-index
    right_wrist_angle_deg: float | None = None

    # Lower body joint angles
    left_knee_flex_deg: float | None = None   # hip-knee-ankle, 180°=straight
    right_knee_flex_deg: float | None = None

    # Hip hinge: torso vector vs mean thigh vector
    hip_hinge_deg: float | None = None        # 180°=straight, 90°=folded 90°

    # Arm-torso angles (upper arm vs torso vector, unsigned)
    left_arm_torso_angle_deg: float | None = None   # 0°=arm beside body
    right_arm_torso_angle_deg: float | None = None

    # Spine angle relative to world vertical (all 3 axes)
    spine_angle_vs_vertical_deg: float | None = None  # 0°=upright, unsigned


def _three_point_angle(a, b, c) -> float | None:
    """Compute the angle at point *b* formed by points a-b-c (in degrees).

    Returns None if any vector has zero length (landmarks overlapping).
    Uses world landmarks (x, y, z).
    """
    ba_x, ba_y, ba_z = a.x - b.x, a.y - b.y, a.z - b.z
    bc_x, bc_y, bc_z = c.x - b.x, c.y - b.y, c.z - b.z
    dot = ba_x * bc_x + ba_y * bc_y + ba_z * bc_z
    mag_ba = math.sqrt(ba_x**2 + ba_y**2 + ba_z**2)
    mag_bc = math.sqrt(bc_x**2 + bc_y**2 + bc_z**2)
    if mag_ba < 1e-9 or mag_bc < 1e-9:
        return None
    cos_angle = max(-1.0, min(1.0, dot / (mag_ba * mag_bc)))
    return math.degrees(math.acos(cos_angle))


def _angle_between_vectors(v1, v2) -> float | None:
    """Angle in degrees between two 3-tuples v1 and v2, or None on degeneracy.

    Uses the standard cosine formula with clamping to handle floating-point
    edge cases near ±1. Returns values in [0°, 180°].
    """
    dot = v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]
    mag1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2 + v1[2] ** 2)
    mag2 = math.sqrt(v2[0] ** 2 + v2[1] ** 2 + v2[2] ** 2)
    if mag1 == 0.0 or mag2 == 0.0:
        return None
    cos_a = max(-1.0, min(1.0, dot / (mag1 * mag2)))
    return math.degrees(math.acos(cos_a))


class PoseProcessor:
    """Computes golf pose angles from MediaPipe world landmarks.

    Follows the project's ``update()`` / ``reset()`` pattern.
    """

    def __init__(
        self,
        pose_filter: PoseTrajectoryFilter | None = None,
    ) -> None:
        self._prev_result: GolfPoseResult | None = None
        self._com = CoMEstimator()
        self._filter = pose_filter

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

        # --- Limb joint angles ---
        left_elbow_angle = None
        right_elbow_angle = None
        left_wrist_angle = None
        right_wrist_angle = None
        try:
            left_elbow_angle = _three_point_angle(
                wl[LEFT_SHOULDER], wl[LEFT_ELBOW], wl[LEFT_WRIST])
            right_elbow_angle = _three_point_angle(
                wl[RIGHT_SHOULDER], wl[RIGHT_ELBOW], wl[RIGHT_WRIST])
            left_wrist_angle = _three_point_angle(
                wl[LEFT_ELBOW], wl[LEFT_WRIST], wl[LEFT_INDEX])
            right_wrist_angle = _three_point_angle(
                wl[RIGHT_ELBOW], wl[RIGHT_WRIST], wl[RIGHT_INDEX])
        except (IndexError, TypeError):
            pass

        # --- Knee flex (hip-knee-ankle) ---
        left_knee_flex = None
        right_knee_flex = None
        try:
            left_knee_flex = _three_point_angle(
                wl[LEFT_HIP], wl[LEFT_KNEE], wl[LEFT_ANKLE])
            right_knee_flex = _three_point_angle(
                wl[RIGHT_HIP], wl[RIGHT_KNEE], wl[RIGHT_ANKLE])
        except (IndexError, TypeError):
            pass

        # --- Hip hinge (torso vector vs mean thigh vector) ---
        hip_hinge = None
        try:
            mid_knee_x = (wl[LEFT_KNEE].x + wl[RIGHT_KNEE].x) / 2
            mid_knee_y = (wl[LEFT_KNEE].y + wl[RIGHT_KNEE].y) / 2
            mid_knee_z = (wl[LEFT_KNEE].z + wl[RIGHT_KNEE].z) / 2
            torso_vec = (sx, sy, sz)
            thigh_vec = (
                mid_knee_x - mid_hip_x,
                mid_knee_y - mid_hip_y,
                mid_knee_z - mid_hip_z,
            )
            hip_hinge = _angle_between_vectors(torso_vec, thigh_vec)
        except (IndexError, TypeError):
            pass

        # --- Arm-torso angles (upper arm vs torso vector) ---
        left_arm_torso = None
        right_arm_torso = None
        try:
            torso_vec = (sx, sy, sz)
            l_arm_vec = (
                wl[LEFT_ELBOW].x - wl[LEFT_SHOULDER].x,
                wl[LEFT_ELBOW].y - wl[LEFT_SHOULDER].y,
                wl[LEFT_ELBOW].z - wl[LEFT_SHOULDER].z,
            )
            r_arm_vec = (
                wl[RIGHT_ELBOW].x - wl[RIGHT_SHOULDER].x,
                wl[RIGHT_ELBOW].y - wl[RIGHT_SHOULDER].y,
                wl[RIGHT_ELBOW].z - wl[RIGHT_SHOULDER].z,
            )
            left_arm_torso = _angle_between_vectors(torso_vec, l_arm_vec)
            right_arm_torso = _angle_between_vectors(torso_vec, r_arm_vec)
        except (IndexError, TypeError):
            pass

        # --- Spine vs world vertical (-Y in MediaPipe world coords) ---
        spine_vs_vertical = _angle_between_vectors(
            (sx, sy, sz), (0.0, -1.0, 0.0)
        )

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
            left_elbow_angle_deg=left_elbow_angle,
            right_elbow_angle_deg=right_elbow_angle,
            left_wrist_angle_deg=left_wrist_angle,
            right_wrist_angle_deg=right_wrist_angle,
            left_knee_flex_deg=left_knee_flex,
            right_knee_flex_deg=right_knee_flex,
            hip_hinge_deg=hip_hinge,
            left_arm_torso_angle_deg=left_arm_torso,
            right_arm_torso_angle_deg=right_arm_torso,
            spine_angle_vs_vertical_deg=spine_vs_vertical,
        )

        com = self._com.estimate(wl)
        if com is not None:
            result.com_x = com.x
            result.com_y = com.y
            result.com_z = com.z
            result.com_sway_mm = (com.x - mid_hip_x) * 1000

        if self._filter is not None:
            result = self._apply_filter(result)

        self._prev_result = result
        return result

    def _apply_filter(self, result: GolfPoseResult) -> GolfPoseResult:
        """Apply trajectory filter to all angle channels in the result."""
        filt = self._filter
        filtered = filt.filter({
            "hip_rotation_deg": result.hip_rotation_deg,
            "shoulder_rotation_deg": result.shoulder_rotation_deg,
            "x_factor_deg": result.x_factor_deg,
            "spine_angle_deg": result.spine_angle_deg,
            "torso_forward_bend_deg": result.torso_forward_bend_deg,
            "torso_side_bend_deg": result.torso_side_bend_deg,
            "pelvis_forward_bend_deg": result.pelvis_forward_bend_deg,
            "pelvis_side_bend_deg": result.pelvis_side_bend_deg,
            "left_elbow_angle_deg": result.left_elbow_angle_deg,
            "right_elbow_angle_deg": result.right_elbow_angle_deg,
            "left_wrist_angle_deg": result.left_wrist_angle_deg,
            "right_wrist_angle_deg": result.right_wrist_angle_deg,
            "left_knee_flex_deg": result.left_knee_flex_deg,
            "right_knee_flex_deg": result.right_knee_flex_deg,
            "hip_hinge_deg": result.hip_hinge_deg,
            "left_arm_torso_angle_deg": result.left_arm_torso_angle_deg,
            "right_arm_torso_angle_deg": result.right_arm_torso_angle_deg,
            "spine_angle_vs_vertical_deg": result.spine_angle_vs_vertical_deg,
            "com_sway_mm": result.com_sway_mm,
        })
        return GolfPoseResult(
            hip_rotation_deg=filtered["hip_rotation_deg"],
            shoulder_rotation_deg=filtered["shoulder_rotation_deg"],
            x_factor_deg=filtered["x_factor_deg"],
            spine_angle_deg=filtered["spine_angle_deg"],
            timestamp=result.timestamp,
            has_landmarks=result.has_landmarks,
            com_x=result.com_x,
            com_y=result.com_y,
            com_z=result.com_z,
            com_sway_mm=filtered["com_sway_mm"],
            torso_forward_bend_deg=filtered["torso_forward_bend_deg"],
            torso_side_bend_deg=filtered["torso_side_bend_deg"],
            pelvis_forward_bend_deg=filtered["pelvis_forward_bend_deg"],
            pelvis_side_bend_deg=filtered["pelvis_side_bend_deg"],
            left_elbow_angle_deg=filtered["left_elbow_angle_deg"],
            right_elbow_angle_deg=filtered["right_elbow_angle_deg"],
            left_wrist_angle_deg=filtered["left_wrist_angle_deg"],
            right_wrist_angle_deg=filtered["right_wrist_angle_deg"],
            left_knee_flex_deg=filtered["left_knee_flex_deg"],
            right_knee_flex_deg=filtered["right_knee_flex_deg"],
            hip_hinge_deg=filtered["hip_hinge_deg"],
            left_arm_torso_angle_deg=filtered["left_arm_torso_angle_deg"],
            right_arm_torso_angle_deg=filtered["right_arm_torso_angle_deg"],
            spine_angle_vs_vertical_deg=filtered["spine_angle_vs_vertical_deg"],
        )

    def reset(self) -> None:
        """Clear previous result and filter state."""
        self._prev_result = None
        if self._filter is not None:
            self._filter.reset()
