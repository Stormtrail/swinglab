"""Multi-Kinect v2 lifecycle manager.

Manages up to 4 Kinect sensors, each on its own USB 3.0 controller.
Each Kinect runs in its own capture thread. A shared coordinate system
is established via extrinsic calibration (rotation + translation) so
joint data from all sensors can be fused into a single skeleton.

Calibration is stored per-serial-number pair so repositioning a single
sensor only requires recalibrating that one.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QObject, Signal

from .kinect_capture import KinectCaptureThread, KinectFrame, KinectJoint, enumerate_kinects
from .kinect_pose_processor import KinectPoseProcessor


_CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "shanktuary")
_CALIB_FILE = os.path.join(_CONFIG_DIR, "kinect_calibration.json")


@dataclass
class KinectExtrinsics:
    """Rigid transform from one Kinect's coordinate system to the reference.

    Stored as a 3x3 rotation matrix (row-major) and a 3-element translation.
    """

    rotation: list[list[float]] = field(
        default_factory=lambda: [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    )
    translation: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])

    def transform_point(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        """Apply rotation + translation to a point."""
        r = self.rotation
        t = self.translation
        nx = r[0][0] * x + r[0][1] * y + r[0][2] * z + t[0]
        ny = r[1][0] * x + r[1][1] * y + r[1][2] * z + t[1]
        nz = r[2][0] * x + r[2][1] * y + r[2][2] * z + t[2]
        return (nx, ny, nz)

    def transform_joint(self, joint: KinectJoint) -> KinectJoint:
        """Transform a joint into the reference coordinate system."""
        nx, ny, nz = self.transform_point(joint.x, joint.y, joint.z)
        return KinectJoint(x=nx, y=ny, z=nz, confidence=joint.confidence)

    def to_dict(self) -> dict:
        return {"rotation": self.rotation, "translation": self.translation}

    @classmethod
    def from_dict(cls, d: dict) -> KinectExtrinsics:
        return cls(rotation=d["rotation"], translation=d["translation"])


@dataclass
class KinectSlot:
    """State for a single Kinect sensor."""

    kinect_id: str
    serial: str
    device_index: int
    thread: KinectCaptureThread | None = None
    processor: KinectPoseProcessor | None = None
    extrinsics: KinectExtrinsics = field(default_factory=KinectExtrinsics)
    is_reference: bool = False  # the reference sensor (identity extrinsics)
    last_frame: KinectFrame | None = None


class KinectManager(QObject):
    """Manages multiple Kinect v2 sensors and fuses their data."""

    # Emits per-sensor: (kinect_id, KinectFrame, GolfPoseResult | None)
    frame_ready = Signal(str, object, object)
    # Emits fused skeleton when multi-sensor fusion is active
    fused_skeleton_ready = Signal(object)  # list[KinectJoint] (25 joints)
    kinect_error = Signal(str, str)  # (kinect_id, message)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._slots: dict[str, KinectSlot] = {}
        self._id_counter = 0
        self._calibration: dict[str, KinectExtrinsics] = {}  # serial → extrinsics
        self._load_calibration()

    @property
    def slots(self) -> dict[str, KinectSlot]:
        return dict(self._slots)

    @property
    def device_count(self) -> int:
        return len(self._slots)

    def add_kinect(self, device_index: int, serial: str,
                   is_reference: bool = False) -> str:
        """Add and start a Kinect sensor. Returns the kinect_id."""
        self._id_counter += 1
        kinect_id = f"kinect_{self._id_counter}"

        # Load extrinsics if previously calibrated
        ext = self._calibration.get(serial, KinectExtrinsics())

        thread = KinectCaptureThread(device_index=device_index, serial=serial)
        processor = KinectPoseProcessor()

        slot = KinectSlot(
            kinect_id=kinect_id,
            serial=serial,
            device_index=device_index,
            thread=thread,
            processor=processor,
            extrinsics=ext,
            is_reference=is_reference,
        )
        self._slots[kinect_id] = slot

        thread.frame_ready.connect(
            lambda kf, kid=kinect_id: self._on_frame(kid, kf)
        )
        thread.error.connect(
            lambda msg, kid=kinect_id: self._on_error(kid, msg)
        )
        thread.start()
        return kinect_id

    def add_all_kinects(self) -> list[str]:
        """Discover and add all connected Kinect sensors.

        The first sensor becomes the reference (identity extrinsics).
        Returns list of kinect_ids.
        """
        devices = enumerate_kinects()
        ids = []
        for i, dev in enumerate(devices):
            kid = self.add_kinect(
                device_index=dev["index"],
                serial=dev["serial"],
                is_reference=(i == 0),
            )
            ids.append(kid)
        return ids

    def remove_kinect(self, kinect_id: str) -> None:
        slot = self._slots.pop(kinect_id, None)
        if slot is None:
            return
        if slot.thread is not None:
            slot.thread.stop()
            slot.thread = None
        if slot.processor is not None:
            slot.processor.reset()

    def stop_all(self) -> None:
        for kid in list(self._slots):
            self.remove_kinect(kid)

    def set_extrinsics(self, serial: str, extrinsics: KinectExtrinsics) -> None:
        """Set the extrinsic calibration for a sensor and persist it."""
        self._calibration[serial] = extrinsics
        for slot in self._slots.values():
            if slot.serial == serial:
                slot.extrinsics = extrinsics
        self._save_calibration()

    def fuse_skeletons(self) -> list[KinectJoint] | None:
        """Fuse the most recent skeleton data from all sensors.

        For each joint, takes the highest-confidence reading across all
        sensors (after transforming into the reference coordinate system).
        Returns None if no sensor has skeleton data.
        """
        # Collect all transformed joint sets
        all_joints: list[list[KinectJoint]] = []
        for slot in self._slots.values():
            if slot.last_frame is None or slot.last_frame.joints is None:
                continue
            transformed = [
                slot.extrinsics.transform_joint(j) for j in slot.last_frame.joints
            ]
            all_joints.append(transformed)

        if not all_joints:
            return None

        # For each of the 25 joints, pick the highest-confidence observation
        num_joints = 25
        fused = []
        for j_idx in range(num_joints):
            best = None
            best_conf = -1.0
            for joints in all_joints:
                if j_idx < len(joints) and joints[j_idx].confidence > best_conf:
                    best = joints[j_idx]
                    best_conf = joints[j_idx].confidence
            if best is not None:
                fused.append(best)
            else:
                fused.append(KinectJoint(0, 0, 0, 0))

        return fused

    # ---- Internal ----

    def _on_frame(self, kinect_id: str, kf: KinectFrame) -> None:
        slot = self._slots.get(kinect_id)
        if slot is None:
            return

        slot.last_frame = kf

        # Process pose for this sensor individually
        result = None
        if slot.processor is not None:
            result = slot.processor.update(kf)

        self.frame_ready.emit(kinect_id, kf, result)

        # If we have multiple sensors, attempt fusion
        if self.device_count > 1:
            fused = self.fuse_skeletons()
            if fused is not None:
                self.fused_skeleton_ready.emit(fused)

    def _on_error(self, kinect_id: str, msg: str) -> None:
        self.kinect_error.emit(kinect_id, msg)
        self._slots.pop(kinect_id, None)

    def _save_calibration(self) -> None:
        os.makedirs(_CONFIG_DIR, exist_ok=True)
        data = {serial: ext.to_dict() for serial, ext in self._calibration.items()}
        with open(_CALIB_FILE, "w") as f:
            json.dump(data, f, indent=2)

    def _load_calibration(self) -> None:
        if not os.path.isfile(_CALIB_FILE):
            return
        try:
            with open(_CALIB_FILE) as f:
                data = json.load(f)
            self._calibration = {
                serial: KinectExtrinsics.from_dict(ext)
                for serial, ext in data.items()
            }
        except (json.JSONDecodeError, KeyError):
            self._calibration = {}
