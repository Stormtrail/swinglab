"""Multi-camera lifecycle manager."""

from __future__ import annotations

import itertools
import logging
from dataclasses import dataclass, field

log = logging.getLogger("shanktuary.camera")

from PySide6.QtCore import QObject, Signal

from .capture import CameraCaptureThread, CaptureStats, PoseFrame
from .pose_processor import PoseProcessor
from wbb_golf.processing.pose_filter import PoseTrajectoryFilter


@dataclass
class CameraSlot:
    """State for a single camera."""

    camera_id: str
    device_index: int
    label: str
    thread: CameraCaptureThread | None = None
    processor: PoseProcessor | None = None
    pose_enabled: bool = True
    width: int | None = None
    height: int | None = None
    fps: float = 30.0
    backend: int | None = None  # cv2 backend constant
    rotation: int = 0  # 0, 90, 180, or 270 degrees clockwise


class CameraManager(QObject):
    """Owns multiple camera slots and routes frames by camera_id."""

    frame_ready = Signal(str, object, object)  # (camera_id, PoseFrame, GolfPoseResult|None)
    camera_error = Signal(str, str)             # (camera_id, error_message)
    settings_applied = Signal(str, int, int, float)  # (camera_id, actual_w, actual_h, actual_fps)
    capture_stats = Signal(str, object)         # (camera_id, CaptureStats)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._slots: dict[str, CameraSlot] = {}
        self._id_counter = itertools.count(1)

    @property
    def slots(self) -> dict[str, CameraSlot]:
        return dict(self._slots)

    def add_camera(self, device_index: int, label: str,
                   pose_enabled: bool = True, width: int | None = None,
                   height: int | None = None, fps: float = 30.0,
                   backend: int | None = None,
                   rotation: int = 0) -> str:
        """Add and start a camera. Returns the camera_id."""
        camera_id = f"cam_{next(self._id_counter)}"

        pose_filter = PoseTrajectoryFilter(sample_rate_hz=fps)
        processor = PoseProcessor(pose_filter=pose_filter)
        thread = CameraCaptureThread(
            device_index=device_index,
            target_fps=fps,
            pose_enabled=pose_enabled,
            width=width,
            height=height,
            backend=backend,
            rotation=rotation,
        )

        slot = CameraSlot(
            camera_id=camera_id,
            device_index=device_index,
            label=label,
            thread=thread,
            processor=processor,
            pose_enabled=pose_enabled,
            width=width,
            height=height,
            fps=fps,
            backend=backend,
            rotation=rotation,
        )
        self._slots[camera_id] = slot

        # Connect signals with camera_id binding
        thread.frame_ready.connect(
            lambda pf, cid=camera_id: self._on_frame(cid, pf)
        )
        thread.error.connect(
            lambda msg, cid=camera_id: self._on_error(cid, msg)
        )
        thread.settings_ready.connect(
            lambda aw, ah, af, cid=camera_id: self.settings_applied.emit(cid, aw, ah, af)
        )
        thread.stats_updated.connect(
            lambda stats, cid=camera_id: self.capture_stats.emit(cid, stats)
        )
        thread.start()
        return camera_id

    def remove_camera(self, camera_id: str) -> None:
        """Stop and remove a camera slot."""
        slot = self._slots.pop(camera_id, None)
        if slot is None:
            return
        if slot.thread is not None:
            slot.thread.stop()
            slot.thread = None
        if slot.processor is not None:
            slot.processor.reset()
            slot.processor = None

    def toggle_pose(self, camera_id: str) -> bool:
        """Toggle pose detection for a camera. Returns the new state."""
        slot = self._slots.get(camera_id)
        if slot is None:
            return False
        slot.pose_enabled = not slot.pose_enabled
        if slot.thread is not None:
            slot.thread.set_pose_enabled(slot.pose_enabled)
        return slot.pose_enabled

    def get_fps(self, camera_id: str) -> float:
        """Return the actual fps for a camera (default 30.0 if unknown)."""
        slot = self._slots.get(camera_id)
        if slot is not None and slot.thread is not None:
            return slot.thread.actual_fps
        return 30.0

    def get_settings(self, camera_id: str) -> tuple[int, int, float]:
        """Return (actual_width, actual_height, actual_fps) for a camera."""
        slot = self._slots.get(camera_id)
        if slot is not None and slot.thread is not None:
            return (
                slot.thread.actual_width,
                slot.thread.actual_height,
                slot.thread.actual_fps,
            )
        return (0, 0, 30.0)

    def update_camera_settings(self, camera_id: str, width: int,
                               height: int, fps: float,
                               rotation: int = 0) -> None:
        """Restart a camera thread with new resolution/fps/rotation settings."""
        import time as _time

        slot = self._slots.get(camera_id)
        if slot is None:
            return

        # Stop old thread and wait for it to fully release the device.
        # On Windows (MSMF), the OS needs a moment after cap.release()
        # before the device can be reopened.
        if slot.thread is not None:
            slot.thread.stop()
            if not slot.thread.wait(5000):
                log.warning("Camera %s: old thread did not stop within 5 s",
                            camera_id)
            # Give the OS time to release the device handle
            _time.sleep(0.5)

        # Create new thread with updated settings
        thread = CameraCaptureThread(
            device_index=slot.device_index,
            target_fps=fps,
            pose_enabled=slot.pose_enabled,
            width=width,
            height=height,
            backend=slot.backend,
            rotation=rotation,
        )
        thread.frame_ready.connect(
            lambda pf, cid=camera_id: self._on_frame(cid, pf)
        )
        thread.error.connect(
            lambda msg, cid=camera_id: self._on_error(cid, msg)
        )
        thread.settings_ready.connect(
            lambda aw, ah, af, cid=camera_id: self.settings_applied.emit(cid, aw, ah, af)
        )
        thread.stats_updated.connect(
            lambda stats, cid=camera_id: self.capture_stats.emit(cid, stats)
        )

        slot.thread = thread
        slot.width = width
        slot.height = height
        slot.fps = fps
        slot.rotation = rotation

        # Reset processor for fresh pose state and update filter sample rate
        if slot.processor is not None:
            slot.processor.reset()
            if slot.processor._filter is not None:
                slot.processor._filter.sample_rate_hz = fps

        thread.start()

    def stop_all(self) -> None:
        """Stop all camera threads."""
        for camera_id in list(self._slots):
            self.remove_camera(camera_id)

    def _on_frame(self, camera_id: str, pose_frame: PoseFrame) -> None:
        slot = self._slots.get(camera_id)
        if slot is None:
            return
        result = None
        if slot.processor is not None:
            result = slot.processor.update(pose_frame)
        self.frame_ready.emit(camera_id, pose_frame, result)

    def _on_error(self, camera_id: str, msg: str) -> None:
        self.camera_error.emit(camera_id, msg)
        # Clean up the failed slot
        slot = self._slots.pop(camera_id, None)
        if slot is not None:
            slot.thread = None
            if slot.processor is not None:
                slot.processor.reset()
                slot.processor = None
