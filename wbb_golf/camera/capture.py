"""Camera capture thread with MediaPipe pose estimation."""

from __future__ import annotations

import logging
import os
import sys
import time
import urllib.request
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


class CameraCaptureThread(QThread):
    """Background thread that grabs webcam frames and runs MediaPipe Pose.

    All heavy imports (cv2, mediapipe) happen inside ``run()`` so the rest of
    the application works even when these packages are not installed.
    """

    frame_ready = Signal(object)  # PoseFrame
    error = Signal(str)

    def __init__(self, device_index: int = 0, target_fps: float = 30.0,
                 pose_enabled: bool = True, width: int | None = None,
                 height: int | None = None, parent=None) -> None:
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
        """Try to open the camera, testing multiple backends on Windows.

        Returns an opened VideoCapture or None on failure.
        On Windows, some cameras only work with MSMF (e.g. Razer Kiyo)
        while others only work with DirectShow (e.g. Logitech C920).
        We try both backends with warm-up frames to find the one that
        delivers valid data.

        Resolution/FPS settings are applied before warm-up, since setting
        them after can reset the DirectShow filter graph.
        """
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

        # Windows: try backends in order, validate frames.
        # Cameras need warm-up frames before delivering real data.
        # Some cameras (Razer Kiyo) only work with MSMF, others
        # (Logitech C920) only with DirectShow.  Device indices may
        # also differ between backends, so on retry we scan all indices.
        _WARMUP_FRAMES = 30
        _MEAN_THRESH = 15.0
        _STD_THRESH = 20.0  # real images have spatial variation

        def _try_open(idx, backend, name):
            """Try opening camera at *idx* with *backend*.

            Returns an opened VideoCapture if the frame passes validation,
            otherwise releases the capture and returns None.
            """
            cap = cv2.VideoCapture(idx, backend)
            if not cap.isOpened():
                log.info("Camera %s: %s backend failed to open", idx, name)
                return None

            self._apply_camera_settings(cap, cv2)

            last_mean = 0.0
            last_std = 0.0
            for i in range(_WARMUP_FRAMES):
                ok, test_frame = cap.read()
                if not ok or test_frame is None:
                    continue
                last_mean = float(test_frame.mean())
                last_std = float(test_frame.std())
                if last_mean >= _MEAN_THRESH and last_std >= _STD_THRESH:
                    log.info(
                        "Camera %s: using %s backend "
                        "(valid frame after %d reads, mean=%.1f, std=%.1f)",
                        idx, name, i + 1, last_mean, last_std,
                    )
                    return cap

            log.info(
                "Camera %s: %s backend rejected after %d frames "
                "(last mean=%.1f, std=%.1f)",
                idx, name, _WARMUP_FRAMES, last_mean, last_std,
            )
            cap.release()
            return None

        # --- Pass 1: try requested index with each backend ---
        for backend, name in [(cv2.CAP_MSMF, "MSMF"), (cv2.CAP_DSHOW, "DirectShow")]:
            log.info("Opening camera device %s with %s backend",
                     self._device_index, name)
            cap = _try_open(self._device_index, backend, name)
            if cap is not None:
                return cap

        # --- Pass 2: MSMF may use different device indices than DirectShow.
        #     Wait for any leftover handles to release, then scan all indices
        #     with MSMF first (preferred), then DirectShow. ---
        log.info("Pass 1 failed — retrying with index scan after delay")
        time.sleep(1.5)

        for backend, name in [(cv2.CAP_MSMF, "MSMF"), (cv2.CAP_DSHOW, "DirectShow")]:
            for idx in range(10):
                if idx == self._device_index:
                    continue  # already tried
                log.info("Retry: trying index %d with %s", idx, name)
                cap = _try_open(idx, backend, name)
                if cap is not None:
                    log.info("Camera found at alternate index %d (%s) "
                             "instead of requested %d",
                             idx, name, self._device_index)
                    return cap

        # --- Pass 3: retry original index one more time (lock may have cleared) ---
        log.info("Index scan failed — final retry on original index after delay")
        time.sleep(1.5)
        for backend, name in [(cv2.CAP_MSMF, "MSMF"), (cv2.CAP_DSHOW, "DirectShow")]:
            log.info("Final retry: device %s with %s", self._device_index, name)
            cap = _try_open(self._device_index, backend, name)
            if cap is not None:
                return cap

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
        max_failures = 90  # ~3 seconds at 30fps
        frames_read = 0

        try:
            while self._running:
                t0 = time.monotonic()
                ok, frame = cap.read()
                if not ok:
                    consecutive_failures += 1
                    if consecutive_failures == 1:
                        log.warning("Camera %s: frame read failed", self._device_index)
                    if consecutive_failures >= max_failures:
                        log.error(
                            "Camera %s: %d consecutive read failures, giving up",
                            self._device_index, consecutive_failures,
                        )
                        self.error.emit(
                            f"Camera {self._device_index} stopped responding"
                        )
                        break
                    time.sleep(0.01)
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

                # Normalise to 3-channel contiguous BGR regardless of codec
                if frame.ndim == 2:
                    # Greyscale (e.g. IR camera) → BGR
                    frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
                elif frame.ndim == 3 and frame.shape[2] == 4:
                    # BGRA → BGR
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
                if not frame.flags["C_CONTIGUOUS"]:
                    frame = np.ascontiguousarray(frame)

                frame_ts_ms += int(interval * 1000)

                landmarks = None
                world_landmarks = None
                if self._pose_enabled and landmarker is not None:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    result = landmarker.detect_for_video(mp_image, frame_ts_ms)
                    if result.pose_landmarks:
                        landmarks = result.pose_landmarks[0]
                    if result.pose_world_landmarks:
                        world_landmarks = result.pose_world_landmarks[0]

                pf = PoseFrame(
                    image=frame.copy(),
                    timestamp=time.monotonic(),
                    landmarks=landmarks,
                    world_landmarks=world_landmarks,
                )
                self.frame_ready.emit(pf)

                elapsed = time.monotonic() - t0
                sleep_time = interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
        finally:
            if landmarker is not None:
                landmarker.close()
            cap.release()

    def stop(self) -> None:
        """Request the capture loop to stop and wait for the thread."""
        self._running = False
        self.wait(3000)
