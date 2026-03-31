"""Camera capture thread with MediaPipe pose estimation."""

from __future__ import annotations

import logging
import os
import sys
import time
import urllib.request
from collections import deque
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QThread, Signal

log = logging.getLogger("shanktuary.camera")

_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)
_MODEL_DIR = os.path.join(os.path.expanduser("~"), ".cache", "wbb-golf")
_MODEL_PATH = os.path.join(_MODEL_DIR, "pose_landmarker_lite.task")


def _ensure_model() -> str:
    """Download the pose landmarker model if it doesn't exist yet."""
    if os.path.isfile(_MODEL_PATH):
        return _MODEL_PATH
    os.makedirs(_MODEL_DIR, exist_ok=True)
    urllib.request.urlretrieve(_MODEL_URL, _MODEL_PATH)
    return _MODEL_PATH


@dataclass
class PoseFrame:
    """A single camera frame with optional pose landmarks."""

    image: np.ndarray  # BGR frame (H, W, 3)
    timestamp: float  # time.monotonic()
    landmarks: list | None  # normalised landmarks (for drawing)
    world_landmarks: list | None  # world landmarks with z-depth (for angle math)
    width: int = 0
    height: int = 0

    def __post_init__(self) -> None:
        if self.width == 0:
            self.height, self.width = self.image.shape[:2]


@dataclass
class CaptureStats:
    """Rolling capture health statistics for a single camera."""

    measured_fps: float = 0.0  # actual throughput over recent window
    drop_count: int = 0  # total frames where processing exceeded budget
    load_pct: float = 0.0  # avg processing time as % of frame budget


class CameraCaptureThread(QThread):
    """Background thread that grabs webcam frames and runs MediaPipe Pose.

    All heavy imports (cv2, mediapipe) happen inside ``run()`` so the rest of
    the application works even when these packages are not installed.
    """

    frame_ready = Signal(object)  # PoseFrame
    error = Signal(str)
    settings_ready = Signal(int, int, float)  # actual_width, actual_height, actual_fps
    stats_updated = Signal(object)  # CaptureStats

    def __init__(self, device_index: int = 0, target_fps: float = 30.0,
                 pose_enabled: bool = True, width: int | None = None,
                 height: int | None = None, backend: int | None = None,
                 rotation: int = 0, parent=None) -> None:
        super().__init__(parent)
        self._device_index = device_index
        self._target_fps = target_fps
        self._actual_fps = target_fps
        self._width = width
        self._height = height
        self._actual_width = width or 0
        self._actual_height = height or 0
        self._running = False
        self._pose_enabled = pose_enabled
        self._backend = backend  # cv2 backend constant from enumeration
        self._rotation = rotation  # 0, 90, 180, or 270 degrees clockwise
        # Capture health stats
        self._frame_times: deque[float] = deque(maxlen=60)
        self._load_samples: deque[float] = deque(maxlen=60)
        self._drop_count = 0
        self._stats_interval = 30  # emit stats every N frames

    @property
    def actual_fps(self) -> float:
        """Actual camera fps (detected from hardware, available after run() starts)."""
        return self._actual_fps

    @property
    def actual_width(self) -> int:
        """Actual frame width (available after run() starts)."""
        return self._actual_width

    @property
    def actual_height(self) -> int:
        """Actual frame height (available after run() starts)."""
        return self._actual_height

    def set_pose_enabled(self, enabled: bool) -> None:
        """Toggle pose detection on/off (thread-safe via GIL)."""
        self._pose_enabled = enabled

    def _open_camera(self, cv2):
        """Open the camera using the backend determined during enumeration.

        If a specific backend was set (from enumeration), use it directly.
        Otherwise fall back to trying MSMF then DirectShow on Windows,
        or CAP_ANY on other platforms.
        """
        if self._backend is not None:
            # Backend was determined during enumeration — use it directly
            backend_name = {
                cv2.CAP_MSMF: "MSMF",
                cv2.CAP_DSHOW: "DirectShow",
            }.get(self._backend, str(self._backend))
            log.info("Opening camera device %s with %s backend (from enumeration)",
                     self._device_index, backend_name)
            cap = cv2.VideoCapture(self._device_index, self._backend)
            if not cap.isOpened():
                self.error.emit(
                    f"Cannot open camera device {self._device_index} "
                    f"with {backend_name} backend")
                return None
            self._apply_camera_settings(cap, cv2)
            return cap

        if sys.platform != "win32":
            log.info("Opening camera device %s with default backend",
                     self._device_index)
            cap = cv2.VideoCapture(self._device_index, cv2.CAP_ANY)
            if not cap.isOpened():
                self.error.emit(
                    f"Cannot open camera device {self._device_index}")
                return None
            self._apply_camera_settings(cap, cv2)
            return cap

        # Windows without a stored backend: try MSMF then DirectShow
        for backend, name in [(cv2.CAP_MSMF, "MSMF"), (cv2.CAP_DSHOW, "DirectShow")]:
            log.info("Opening camera device %s with %s backend",
                     self._device_index, name)
            cap = cv2.VideoCapture(self._device_index, backend)
            if cap.isOpened():
                self._apply_camera_settings(cap, cv2)
                log.info("Camera %s: opened with %s", self._device_index, name)
                return cap
            log.info("Camera %s: %s backend failed to open",
                     self._device_index, name)

        log.error("Cannot open camera device %s with any backend",
                  self._device_index)
        self.error.emit(f"Cannot open camera device {self._device_index}")
        return None

    def _apply_camera_settings(self, cap, cv2) -> None:
        """Apply resolution and FPS to an opened capture device."""
        if self._width is not None:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
        if self._height is not None:
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
        cap.set(cv2.CAP_PROP_FPS, self._target_fps)

    def run(self) -> None:
        try:
            import cv2
            import mediapipe as mp
        except ImportError as exc:
            log.error("Camera dependencies missing: %s", exc)
            self.error.emit(
                f"Camera requires opencv-python and mediapipe: {exc}\n"
                "Install with: pip install opencv-python mediapipe"
            )
            return

        try:
            model_path = _ensure_model()
        except Exception as exc:
            log.error("Failed to download pose model: %s", exc)
            self.error.emit(f"Failed to download pose model: {exc}")
            return

        cap = self._open_camera(cv2)
        if cap is None:
            return

        # Read back actual values from hardware
        self._actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        hw_fps = cap.get(cv2.CAP_PROP_FPS)
        if hw_fps > 0:
            self._actual_fps = hw_fps
        else:
            self._actual_fps = self._target_fps
        # Log actual codec in use
        fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC))
        fourcc_str = "".join(chr((fourcc_int >> (8 * i)) & 0xFF) for i in range(4))
        log.info(
            "Camera %s opened: %dx%d @ %.1f fps, codec=%s (requested %sx%s @ %.1f)",
            self._device_index, self._actual_width, self._actual_height,
            self._actual_fps, fourcc_str, self._width, self._height,
            self._target_fps,
        )
        self.settings_ready.emit(
            self._actual_width, self._actual_height, self._actual_fps,
        )

        log.info("Camera %s: loading pose model from %s", self._device_index, model_path)
        try:
            BaseOptions = mp.tasks.BaseOptions
            PoseLandmarker = mp.tasks.vision.PoseLandmarker
            PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
            RunningMode = mp.tasks.vision.RunningMode

            options = PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path),
                running_mode=RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=0.5,
                min_pose_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            landmarker = PoseLandmarker.create_from_options(options)
            log.info("Camera %s: pose model loaded", self._device_index)
        except Exception as exc:
            log.error("Camera %s: pose model failed to load: %s",
                      self._device_index, exc, exc_info=True)
            # Run without pose detection rather than failing entirely
            landmarker = None
            log.info("Camera %s: continuing without pose detection", self._device_index)

        self._running = True
        interval = 1.0 / self._target_fps
        frame_ts_ms = 0
        consecutive_failures = 0
        # Warm-up: some Windows cameras (MSMF) need several seconds
        # after open() before the first frame is available.  Use a
        # generous limit for the initial warm-up (5 s), then switch
        # to a tighter limit once we've received at least one frame.
        warmup_max_failures = 100   # 100 × 0.05 s = 5 s warm-up budget
        runtime_max_failures = 90   # 90 × 0.01 s ≈ 1 s for mid-stream drops
        frames_read = 0

        try:
            while self._running:
                t0 = time.monotonic()
                try:
                    ok, frame = cap.read()
                except Exception as exc:
                    log.error("Camera %s: cap.read() raised: %s",
                              self._device_index, exc)
                    self.error.emit(
                        f"Camera {self._device_index} read error: {exc}")
                    break
                if not ok:
                    consecutive_failures += 1
                    if consecutive_failures == 1:
                        log.warning("Camera %s: frame read failed", self._device_index)
                    max_f = warmup_max_failures if frames_read == 0 else runtime_max_failures
                    if consecutive_failures >= max_f:
                        log.error(
                            "Camera %s: %d consecutive read failures, giving up",
                            self._device_index, consecutive_failures,
                        )
                        self.error.emit(
                            f"Camera {self._device_index} stopped responding"
                        )
                        break
                    # Longer sleep during warm-up, shorter during runtime
                    time.sleep(0.05 if frames_read == 0 else 0.01)
                    continue
                if consecutive_failures > 0:
                    log.info(
                        "Camera %s: recovered after %d failed reads",
                        self._device_index, consecutive_failures,
                    )
                consecutive_failures = 0
                frames_read += 1
                if frames_read == 1:
                    log.info(
                        "Camera %s: first frame received (%dx%d, %d channels, "
                        "stride=%s, contiguous=%s, dtype=%s)",
                        self._device_index, frame.shape[1], frame.shape[0],
                        frame.shape[2] if frame.ndim == 3 else 1,
                        frame.strides, frame.flags["C_CONTIGUOUS"],
                        frame.dtype,
                    )
                    # Diagnostic: save first frame to verify capture data
                    try:
                        debug_path = os.path.join(_MODEL_DIR, "debug_frame.png")
                        cv2.imwrite(debug_path, frame)
                        log.info("Camera %s: debug frame saved to %s",
                                 self._device_index, debug_path)
                    except Exception as exc:
                        log.warning("Camera %s: failed to save debug frame: %s",
                                    self._device_index, exc)

                # Validate frame before processing
                if frame is None or frame.size == 0:
                    continue

                # Normalise to 3-channel contiguous BGR regardless of codec
                try:
                    if frame.ndim == 2:
                        # Greyscale (e.g. IR camera) → BGR
                        frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
                    elif frame.ndim == 3 and frame.shape[2] == 4:
                        # BGRA → BGR
                        frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
                    elif frame.ndim != 3 or frame.shape[2] != 3:
                        log.warning("Camera %s: unexpected frame shape %s, skipping",
                                    self._device_index, frame.shape)
                        continue
                    if not frame.flags["C_CONTIGUOUS"]:
                        frame = np.ascontiguousarray(frame)
                except Exception as exc:
                    log.warning("Camera %s: frame normalisation failed: %s",
                                self._device_index, exc)
                    continue

                # Apply rotation before pose detection so landmarks
                # are computed on the rotated frame.
                if self._rotation == 90:
                    frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
                elif self._rotation == 180:
                    frame = cv2.rotate(frame, cv2.ROTATE_180)
                elif self._rotation == 270:
                    frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)

                frame_ts_ms += int(interval * 1000)

                landmarks = None
                world_landmarks = None
                if self._pose_enabled and landmarker is not None:
                    try:
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                        result = landmarker.detect_for_video(mp_image, frame_ts_ms)
                        if result.pose_landmarks:
                            landmarks = result.pose_landmarks[0]
                        if result.pose_world_landmarks:
                            world_landmarks = result.pose_world_landmarks[0]
                    except Exception as exc:
                        log.warning("Camera %s: pose detection failed: %s",
                                    self._device_index, exc)

                pf = PoseFrame(
                    image=frame.copy(),
                    timestamp=time.monotonic(),
                    landmarks=landmarks,
                    world_landmarks=world_landmarks,
                )
                self.frame_ready.emit(pf)

                elapsed = time.monotonic() - t0
                sleep_time = interval - elapsed

                # Track capture health stats
                self._frame_times.append(time.monotonic())
                self._load_samples.append(elapsed / interval * 100.0)
                if sleep_time <= 0:
                    self._drop_count += 1
                if frames_read % self._stats_interval == 0:
                    self._emit_stats()

                if sleep_time > 0:
                    time.sleep(sleep_time)
        except Exception as exc:
            log.error("Camera %s: capture loop crashed: %s",
                      self._device_index, exc, exc_info=True)
            self.error.emit(f"Camera {self._device_index} error: {exc}")
        finally:
            if landmarker is not None:
                landmarker.close()
            cap.release()

    def _emit_stats(self) -> None:
        """Compute and emit capture health stats from rolling windows."""
        ft = self._frame_times
        if len(ft) >= 2:
            span = ft[-1] - ft[0]
            measured_fps = (len(ft) - 1) / span if span > 0 else 0.0
        else:
            measured_fps = 0.0
        load_pct = sum(self._load_samples) / len(self._load_samples) if self._load_samples else 0.0
        self.stats_updated.emit(CaptureStats(
            measured_fps=measured_fps,
            drop_count=self._drop_count,
            load_pct=min(load_pct, 999.9),
        ))

    def stop(self) -> None:
        """Request the capture loop to stop and wait for the thread."""
        self._running = False
        self.wait(3000)
