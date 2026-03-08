"""Kinect v2 capture thread — cross-platform.

Provides RGB frames, depth frames, and 3D skeleton joint data.
Automatically selects the best available backend:

  **Windows** — Kinect for Windows SDK v2 (via PyKinectV2 or ctypes).
  Includes native body tracking with 25 joints at 30fps. Best accuracy.

  **Linux** — libfreenect2 for RGB+depth. No native body tracking,
  so skeleton comes from MediaPipe on the RGB image enhanced with
  Kinect depth data (see KinectPoseProcessor).

For multi-Kinect setups each instance is bound to a specific device
serial number or index.

Dependencies:
    Windows: pip install pykinect2 comtypes numpy
    Linux:   pip install freenect2  (or build pylibfreenect2)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QThread, Signal


@dataclass
class KinectJoint:
    """A single skeleton joint in Kinect camera space (meters)."""

    x: float  # right (+) / left (-)
    y: float  # up (+) / down (-)
    z: float  # depth, away from sensor (+)
    confidence: float = 1.0  # 0-1, tracking quality


@dataclass
class KinectFrame:
    """One frame from a Kinect v2 sensor."""

    image: np.ndarray               # BGR colour frame (1080p)
    depth: np.ndarray | None        # 16-bit depth in mm (512x424), None if unavailable
    timestamp: float                # time.monotonic()
    serial: str = ""                # device serial number
    joints: list[KinectJoint] | None = None  # 25 tracked joints, None if no skeleton
    width: int = 0
    height: int = 0

    def __post_init__(self) -> None:
        if self.width == 0 and self.image is not None:
            self.height, self.width = self.image.shape[:2]


# Kinect v2 joint indices (matches Microsoft SDK ordering)
KINECT_JOINT_NAMES = [
    "SPINE_BASE",        # 0
    "SPINE_MID",         # 1
    "NECK",              # 2
    "HEAD",              # 3
    "SHOULDER_LEFT",     # 4
    "ELBOW_LEFT",        # 5
    "WRIST_LEFT",        # 6
    "HAND_LEFT",         # 7
    "SHOULDER_RIGHT",    # 8
    "ELBOW_RIGHT",       # 9
    "WRIST_RIGHT",       # 10
    "HAND_RIGHT",        # 11
    "HIP_LEFT",          # 12
    "KNEE_LEFT",         # 13
    "ANKLE_LEFT",        # 14
    "FOOT_LEFT",         # 15
    "HIP_RIGHT",         # 16
    "KNEE_RIGHT",        # 17
    "ANKLE_RIGHT",       # 18
    "FOOT_RIGHT",        # 19
    "SPINE_SHOULDER",    # 20
    "HAND_TIP_LEFT",     # 21
    "THUMB_LEFT",        # 22
    "HAND_TIP_RIGHT",    # 23
    "THUMB_RIGHT",       # 24
]

# Mapping from Kinect joint index → MediaPipe landmark index (approximate).
# This allows downstream code (PoseProcessor, CoMEstimator) to work with
# either source. Joints without a clean mapping are set to -1.
KINECT_TO_MEDIAPIPE = {
    0: 33,   # SPINE_BASE → no direct MP equivalent (use as extra)
    1: 33,   # SPINE_MID → no direct MP equivalent
    2: 33,   # NECK → no direct MP equivalent
    3: 0,    # HEAD → nose (closest)
    4: 11,   # SHOULDER_LEFT → left shoulder
    5: 13,   # ELBOW_LEFT → left elbow
    6: 15,   # WRIST_LEFT → left wrist
    7: 19,   # HAND_LEFT → left index (closest)
    8: 12,   # SHOULDER_RIGHT → right shoulder
    9: 14,   # ELBOW_RIGHT → right elbow
    10: 16,  # WRIST_RIGHT → right wrist
    11: 20,  # HAND_RIGHT → right index (closest)
    12: 23,  # HIP_LEFT → left hip
    13: 25,  # KNEE_LEFT → left knee
    14: 27,  # ANKLE_LEFT → left ankle
    15: 31,  # FOOT_LEFT → left foot index
    16: 24,  # HIP_RIGHT → right hip
    17: 26,  # KNEE_RIGHT → right knee
    18: 28,  # ANKLE_RIGHT → right ankle
    19: 32,  # FOOT_RIGHT → right foot index
    20: 33,  # SPINE_SHOULDER → no direct MP equivalent
    21: 19,  # HAND_TIP_LEFT → left index
    22: 21,  # THUMB_LEFT → left thumb
    23: 20,  # HAND_TIP_RIGHT → right index
    24: 22,  # THUMB_RIGHT → right thumb
}


def kinect_joints_to_mediapipe_landmarks(joints: list[KinectJoint]):
    """Convert 25 Kinect joints into a list mimicking MediaPipe's 33 world landmarks.

    Returns a list of SimpleNamespace objects with .x, .y, .z, .visibility
    matching MediaPipe convention (Y-down, Z-forward). Returns None if joints
    are missing.
    """
    from types import SimpleNamespace

    if joints is None or len(joints) < 25:
        return None

    # Initialize 33 empty landmarks (MediaPipe has 33)
    mp_landmarks = [
        SimpleNamespace(x=0.0, y=0.0, z=0.0, visibility=0.0)
        for _ in range(33)
    ]

    for k_idx, mp_idx in KINECT_TO_MEDIAPIPE.items():
        if mp_idx >= 33:
            continue  # skip joints with no MP equivalent
        kj = joints[k_idx]
        # Kinect: x=right, y=up, z=forward (away from sensor)
        # MediaPipe world: x=right, y=down, z=toward camera (negative of Kinect z)
        mp_landmarks[mp_idx] = SimpleNamespace(
            x=kj.x,
            y=-kj.y,   # flip Y: Kinect up → MP down
            z=-kj.z,   # flip Z: Kinect forward → MP toward-camera
            visibility=kj.confidence,
        )

    # Fill in landmarks that Kinect doesn't have with interpolations
    # Ears (7, 8) — offset from head
    head = mp_landmarks[0]
    if head.visibility > 0:
        mp_landmarks[7] = SimpleNamespace(
            x=head.x - 0.08, y=head.y, z=head.z, visibility=head.visibility * 0.5)
        mp_landmarks[8] = SimpleNamespace(
            x=head.x + 0.08, y=head.y, z=head.z, visibility=head.visibility * 0.5)

    return mp_landmarks


class KinectCaptureThread(QThread):
    """Background thread that captures Kinect v2 RGB + depth + skeleton.

    On Windows: uses the Kinect SDK v2 via ctypes/PyKinectV2 for native
    body tracking (25 joints with true 3D positions).

    On Linux: uses libfreenect2 for RGB+depth only (no native skeleton).
    Skeleton comes from MediaPipe + depth enhancement in KinectPoseProcessor.
    """

    frame_ready = Signal(object)  # KinectFrame
    error = Signal(str)

    def __init__(self, device_index: int = 0, serial: str | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self._device_index = device_index
        self._serial = serial
        self._running = False
        self._actual_fps = 30.0

    @property
    def actual_fps(self) -> float:
        return self._actual_fps

    @property
    def actual_width(self) -> int:
        return 1920

    @property
    def actual_height(self) -> int:
        return 1080

    def run(self) -> None:
        import sys
        if sys.platform == "win32":
            self._run_windows()
        else:
            self._run_linux()

    def _run_windows(self) -> None:
        """Windows: Kinect SDK v2 with native body tracking."""
        try:
            from pykinect2 import PyKinectV2
            from pykinect2 import PyKinectRuntime
        except ImportError:
            self.error.emit(
                "Kinect requires pykinect2 on Windows.\n"
                "Install with: pip install pykinect2 comtypes"
            )
            return

        try:
            kinect = PyKinectRuntime.PyKinectRuntime(
                PyKinectV2.FrameSourceTypes_Color
                | PyKinectV2.FrameSourceTypes_Depth
                | PyKinectV2.FrameSourceTypes_Body
            )
        except Exception as exc:
            self.error.emit(f"Kinect init failed: {exc}")
            return

        self._running = True
        interval = 1.0 / 30.0

        try:
            while self._running:
                t0 = time.monotonic()

                # --- Color frame ---
                color = None
                if kinect.has_new_color_frame():
                    frame = kinect.get_last_color_frame()
                    # Kinect SDK returns BGRA 1920x1080 as flat array
                    color = frame.reshape((1080, 1920, 4))[:, :, :3].copy()

                # --- Depth frame ---
                depth = None
                if kinect.has_new_depth_frame():
                    frame = kinect.get_last_depth_frame()
                    depth = frame.reshape((424, 512)).astype(np.float32)

                # --- Body frame (skeleton) ---
                joints_list = None
                if kinect.has_new_body_frame():
                    bodies = kinect.get_last_body_frame()
                    if bodies is not None:
                        # Find the first tracked body
                        for i in range(kinect.max_body_count):
                            body = bodies.bodies[i]
                            if not body.is_tracked:
                                continue
                            joints_list = []
                            for j_idx in range(PyKinectV2.JointType_Count):
                                joint = body.joints[j_idx]
                                pos = joint.Position
                                # Tracking state: 0=NotTracked, 1=Inferred, 2=Tracked
                                conf = 1.0 if joint.TrackingState == 2 else (
                                    0.5 if joint.TrackingState == 1 else 0.0
                                )
                                joints_list.append(KinectJoint(
                                    x=pos.x, y=pos.y, z=pos.z,
                                    confidence=conf,
                                ))
                            break  # use first tracked body

                if color is not None:
                    kf = KinectFrame(
                        image=color,
                        depth=depth,
                        timestamp=time.monotonic(),
                        serial=f"kinect_{self._device_index}",
                        joints=joints_list,
                    )
                    self.frame_ready.emit(kf)

                elapsed = time.monotonic() - t0
                sleep_time = interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
        except Exception as exc:
            self.error.emit(f"Kinect capture error: {exc}")
        finally:
            kinect.close()

    def _run_linux(self) -> None:
        """Linux: libfreenect2 for RGB+depth (no native body tracking)."""
        try:
            import freenect2
        except ImportError:
            try:
                import pylibfreenect2 as freenect2
            except ImportError:
                self.error.emit(
                    "Kinect requires freenect2 Python bindings on Linux.\n"
                    "Install libfreenect2, then: pip install freenect2"
                )
                return

        try:
            ctx = freenect2.Freenect2()
            num_devices = ctx.enumerateDevices()
            if num_devices == 0:
                self.error.emit("No Kinect v2 devices found. Check USB 3.0 connection.")
                return

            if self._serial:
                serial = self._serial
            else:
                if self._device_index >= num_devices:
                    self.error.emit(
                        f"Kinect index {self._device_index} out of range "
                        f"({num_devices} device(s) found)."
                    )
                    return
                serial = ctx.getDeviceSerialNumber(self._device_index)

            pipeline = freenect2.OpenGLPacketPipeline()
            device = ctx.openDevice(serial, pipeline=pipeline)

            listener = freenect2.SyncMultiFrameListener(
                freenect2.FrameType.Color | freenect2.FrameType.Depth
            )
            device.setColorFrameListener(listener)
            device.setIrAndDepthFrameListener(listener)
            device.start()

        except Exception as exc:
            self.error.emit(f"Kinect init failed: {exc}")
            return

        self._running = True
        interval = 1.0 / 30.0

        try:
            while self._running:
                t0 = time.monotonic()

                frames = listener.waitForNewFrame(timeout=1000)
                if frames is None:
                    continue

                color_frame = frames[freenect2.FrameType.Color]
                depth_frame = frames[freenect2.FrameType.Depth]

                color = np.array(color_frame.asarray(np.uint8))
                if color.shape[2] == 4:
                    color = color[:, :, :3]

                depth = np.array(depth_frame.asarray(np.float32))

                listener.release(frames)

                kf = KinectFrame(
                    image=color,
                    depth=depth,
                    timestamp=time.monotonic(),
                    serial=serial,
                    joints=None,  # no native body tracking on Linux
                )
                self.frame_ready.emit(kf)

                elapsed = time.monotonic() - t0
                sleep_time = interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
        except Exception as exc:
            self.error.emit(f"Kinect capture error: {exc}")
        finally:
            device.stop()
            device.close()

    def stop(self) -> None:
        self._running = False
        self.wait(3000)


def enumerate_kinects() -> list[dict]:
    """Return a list of connected Kinect v2 devices.

    Returns list of {"index": int, "serial": str}.
    On Windows, serial is synthesized as "kinect_N" since the SDK
    doesn't expose serial numbers in the same way.
    """
    import sys

    if sys.platform == "win32":
        return _enumerate_windows()
    return _enumerate_linux()


def _enumerate_windows() -> list[dict]:
    """Windows: check if Kinect SDK detects a sensor."""
    try:
        from pykinect2 import PyKinectV2, PyKinectRuntime
        # The Windows SDK v2 only supports one Kinect per USB controller.
        # Try to init — if it works, there's at least one device.
        # For multiple Kinects, each needs a separate process (SDK limitation).
        kinect = PyKinectRuntime.PyKinectRuntime(PyKinectV2.FrameSourceTypes_Color)
        kinect.close()
        return [{"index": 0, "serial": "kinect_0"}]
    except Exception:
        return []


def _enumerate_linux() -> list[dict]:
    """Linux: use libfreenect2 to find all connected Kinects."""
    try:
        import freenect2
    except ImportError:
        try:
            import pylibfreenect2 as freenect2
        except ImportError:
            return []

    ctx = freenect2.Freenect2()
    n = ctx.enumerateDevices()
    devices = []
    for i in range(n):
        serial = ctx.getDeviceSerialNumber(i)
        devices.append({"index": i, "serial": serial})
    return devices
