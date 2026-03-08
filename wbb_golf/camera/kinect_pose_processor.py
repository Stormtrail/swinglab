"""Golf pose processor using Kinect v2 3D joint data.

Two operating modes:

1. **Kinect joints available** (future: external body tracker provides joints)
   → Uses true 3D joint positions directly. Best accuracy for rotation angles.

2. **Kinect RGB + MediaPipe fallback** (immediate use)
   → Runs MediaPipe on the Kinect's 1080p colour image, then enhances the
   world landmarks with Kinect depth data at each joint location.
   This is better than pure MediaPipe because the Z coordinate comes from
   measured depth rather than model estimation.

Both modes output a GolfPoseResult compatible with the existing pipeline.
"""

from __future__ import annotations

import math

import numpy as np

from .pose_processor import PoseProcessor, GolfPoseResult
from .com_estimator import CoMEstimator
from .kinect_capture import (
    KinectFrame,
    KinectJoint,
    kinect_joints_to_mediapipe_landmarks,
)


# MediaPipe landmark indices (for depth enhancement)
_MP_SHOULDER_L = 11
_MP_SHOULDER_R = 12
_MP_HIP_L = 23
_MP_HIP_R = 24


class KinectPoseProcessor:
    """Computes golf pose angles using Kinect depth or native joints.

    If the KinectFrame has .joints populated (from an external body tracker),
    those are used directly for maximum accuracy.

    Otherwise, if MediaPipe landmarks and a Kinect depth map are both
    available, the MediaPipe Z estimates are replaced with measured depth
    values from the Kinect, giving significantly better rotation angles.
    """

    def __init__(self) -> None:
        self._com = CoMEstimator()
        self._prev_result: GolfPoseResult | None = None

    def update(self, kinect_frame: KinectFrame,
               mediapipe_landmarks=None,
               mediapipe_world_landmarks=None) -> GolfPoseResult | None:
        """Process one frame. Returns GolfPoseResult or None.

        Args:
            kinect_frame: The KinectFrame (always required for depth/joints).
            mediapipe_landmarks: Normalized 2D landmarks from MediaPipe (optional).
            mediapipe_world_landmarks: World landmarks from MediaPipe (optional).
        """
        # Mode 1: Native Kinect skeleton joints
        if kinect_frame.joints is not None and len(kinect_frame.joints) >= 25:
            return self._process_kinect_joints(kinect_frame)

        # Mode 2: MediaPipe landmarks enhanced with Kinect depth
        if mediapipe_world_landmarks is not None and kinect_frame.depth is not None:
            return self._process_depth_enhanced(
                kinect_frame, mediapipe_landmarks, mediapipe_world_landmarks
            )

        # Mode 3: Pure MediaPipe fallback (no depth enhancement)
        if mediapipe_world_landmarks is not None:
            return self._process_mediapipe_only(
                kinect_frame, mediapipe_world_landmarks
            )

        return self._prev_result

    def _process_kinect_joints(self, kf: KinectFrame) -> GolfPoseResult:
        """Compute golf angles from native Kinect 25-joint skeleton."""
        joints = kf.joints

        # Kinect indices: 4=SHOULDER_LEFT, 8=SHOULDER_RIGHT, 12=HIP_LEFT, 16=HIP_RIGHT
        lsh = joints[4]
        rsh = joints[8]
        lhip = joints[12]
        rhip = joints[16]

        # Kinect coords: x=right, y=up, z=forward (depth)
        # Hip rotation in XZ plane
        hip_rot = math.degrees(math.atan2(rhip.z - lhip.z, rhip.x - lhip.x))
        shoulder_rot = math.degrees(math.atan2(rsh.z - lsh.z, rsh.x - lsh.x))
        x_factor = shoulder_rot - hip_rot

        # Spine angle: mid-hip → mid-shoulder, deviation from vertical (Y axis)
        mid_hip_x = (lhip.x + rhip.x) / 2
        mid_hip_y = (lhip.y + rhip.y) / 2
        mid_sh_x = (lsh.x + rsh.x) / 2
        mid_sh_y = (lsh.y + rsh.y) / 2
        dx = mid_sh_x - mid_hip_x
        dy = mid_sh_y - mid_hip_y  # Y is up in Kinect space
        spine_angle = math.degrees(math.atan2(abs(dx), abs(dy)))

        result = GolfPoseResult(
            hip_rotation_deg=hip_rot,
            shoulder_rotation_deg=shoulder_rot,
            x_factor_deg=x_factor,
            spine_angle_deg=spine_angle,
            timestamp=kf.timestamp,
            has_landmarks=True,
        )

        # CoM from converted landmarks
        mp_lm = kinect_joints_to_mediapipe_landmarks(joints)
        if mp_lm is not None:
            com = self._com.estimate(mp_lm)
            if com is not None:
                result.com_x = com.x
                result.com_y = com.y
                result.com_z = com.z
                result.com_sway_mm = (com.x - mid_hip_x) * 1000

        self._prev_result = result
        return result

    def _process_depth_enhanced(self, kf: KinectFrame,
                                mp_landmarks, mp_world_landmarks) -> GolfPoseResult:
        """Enhance MediaPipe world landmarks with Kinect depth measurements."""
        from types import SimpleNamespace

        depth = kf.depth  # 512x424, float32 mm
        depth_h, depth_w = depth.shape[:2]
        color_h, color_w = kf.image.shape[:2]

        # Scale factors: MediaPipe normalized coords → depth image coords
        # Kinect colour is 1920x1080, depth is 512x424
        # Use normalized landmarks (0-1) scaled to depth resolution
        sx = depth_w / 1.0
        sy = depth_h / 1.0

        enhanced = []
        for lm in mp_world_landmarks:
            enhanced.append(SimpleNamespace(
                x=lm.x, y=lm.y, z=lm.z, visibility=getattr(lm, "visibility", 0.9)
            ))

        # Replace Z for key joints using depth map
        if mp_landmarks is not None:
            for idx in range(min(len(mp_landmarks), len(enhanced))):
                nlm = mp_landmarks[idx]
                vis = getattr(nlm, "visibility", 0.0)
                if vis < 0.5:
                    continue

                # Normalized (0-1) → depth pixel
                px = int(nlm.x * depth_w)
                py = int(nlm.y * depth_h)
                px = max(0, min(px, depth_w - 1))
                py = max(0, min(py, depth_h - 1))

                # Sample depth in a small window to handle noise
                x0 = max(0, px - 2)
                x1 = min(depth_w, px + 3)
                y0 = max(0, py - 2)
                y1 = min(depth_h, py + 3)
                patch = depth[y0:y1, x0:x1]
                valid = patch[patch > 0]

                if len(valid) > 0:
                    z_mm = float(np.median(valid))
                    # Convert mm to meters, negate for MediaPipe convention
                    enhanced[idx].z = -(z_mm / 1000.0)

        # Now compute angles from enhanced landmarks
        try:
            lsh = enhanced[_MP_SHOULDER_L]
            rsh = enhanced[_MP_SHOULDER_R]
            lhip = enhanced[_MP_HIP_L]
            rhip = enhanced[_MP_HIP_R]
        except IndexError:
            return self._prev_result or GolfPoseResult(
                0, 0, 0, 0, kf.timestamp, has_landmarks=False
            )

        hip_rot = math.degrees(math.atan2(rhip.z - lhip.z, rhip.x - lhip.x))
        shoulder_rot = math.degrees(math.atan2(rsh.z - lsh.z, rsh.x - lsh.x))
        x_factor = shoulder_rot - hip_rot

        mid_hip_x = (lhip.x + rhip.x) / 2
        mid_hip_y = (lhip.y + rhip.y) / 2
        mid_sh_x = (lsh.x + rsh.x) / 2
        mid_sh_y = (lsh.y + rsh.y) / 2
        dx = mid_sh_x - mid_hip_x
        dy = mid_sh_y - mid_hip_y
        spine_angle = math.degrees(math.atan2(abs(dx), abs(dy)))

        result = GolfPoseResult(
            hip_rotation_deg=hip_rot,
            shoulder_rotation_deg=shoulder_rot,
            x_factor_deg=x_factor,
            spine_angle_deg=spine_angle,
            timestamp=kf.timestamp,
            has_landmarks=True,
        )

        com = self._com.estimate(enhanced)
        if com is not None:
            result.com_x = com.x
            result.com_y = com.y
            result.com_z = com.z
            result.com_sway_mm = (com.x - mid_hip_x) * 1000

        self._prev_result = result
        return result

    def _process_mediapipe_only(self, kf: KinectFrame,
                                mp_world_landmarks) -> GolfPoseResult:
        """Fallback: compute angles from MediaPipe world landmarks only."""
        try:
            lsh = mp_world_landmarks[_MP_SHOULDER_L]
            rsh = mp_world_landmarks[_MP_SHOULDER_R]
            lhip = mp_world_landmarks[_MP_HIP_L]
            rhip = mp_world_landmarks[_MP_HIP_R]
        except (IndexError, TypeError):
            return self._prev_result

        hip_rot = math.degrees(math.atan2(rhip.z - lhip.z, rhip.x - lhip.x))
        shoulder_rot = math.degrees(math.atan2(rsh.z - lsh.z, rsh.x - lsh.x))
        x_factor = shoulder_rot - hip_rot

        mid_hip_x = (lhip.x + rhip.x) / 2
        mid_hip_y = (lhip.y + rhip.y) / 2
        mid_sh_x = (lsh.x + rsh.x) / 2
        mid_sh_y = (lsh.y + rsh.y) / 2
        dx = mid_sh_x - mid_hip_x
        dy = mid_sh_y - mid_hip_y
        spine_angle = math.degrees(math.atan2(abs(dx), abs(dy)))

        result = GolfPoseResult(
            hip_rotation_deg=hip_rot,
            shoulder_rotation_deg=shoulder_rot,
            x_factor_deg=x_factor,
            spine_angle_deg=spine_angle,
            timestamp=kf.timestamp,
            has_landmarks=True,
        )

        com = self._com.estimate(mp_world_landmarks)
        if com is not None:
            result.com_x = com.x
            result.com_y = com.y
            result.com_z = com.z
            result.com_sway_mm = (com.x - mid_hip_x) * 1000

        self._prev_result = result
        return result

    def reset(self) -> None:
        self._prev_result = None
