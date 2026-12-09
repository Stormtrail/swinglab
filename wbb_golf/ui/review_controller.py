"""Frame-accurate review playback engine with its own QTimer."""

from __future__ import annotations

import bisect
import math
import time
from dataclasses import dataclass
from typing import Any

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from ..camera.frame_buffer import BufferedFrame


@dataclass(slots=True)
class ReviewFrame:
    """A single frame delivered during review playback."""

    camera_id: str
    image: np.ndarray
    landmarks: list | None
    world_landmarks: list | None


class ReviewController(QObject):
    """Drives frame-accurate seek / play / pause / step over buffered or file-backed frames."""

    frame_changed = Signal(list)          # list[ReviewFrame]
    playback_finished = Signal()
    position_changed = Signal(int, int)   # (current_frame, total_frames)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._buffers: dict[str, list[BufferedFrame]] = {}
        self._captures: dict[str, Any] = {}  # camera_id -> cv2.VideoCapture
        self._total_frames = 0
        self._current_frame = 0
        self._fps = 30.0
        self._speed = 1.0
        self._playing = False
        self._source: str = ""  # "buffers" or "files"

        # Time-based playback: track wall-clock start to skip frames when behind
        self._play_start_time: float = 0.0
        self._play_start_frame: int = 0

        # File-backed: track expected next frame to avoid expensive seeks
        self._file_next_frame: dict[str, int] = {}
        self._file_timestamps: dict[str, list[float]] = {}

        # Timestamp-based multi-camera sync (SHA-28):
        # The primary camera drives the timeline; secondary cameras look up
        # frames by closest timestamp rather than using the same frame index.
        self._primary_cam: str = ""
        self._primary_timestamps: list[float] = []

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_timer)

    # -- loading --------------------------------------------------------------

    def load_from_buffers(self, buffers: dict[str, list[BufferedFrame]]) -> None:
        """Load review data from in-memory frame buffers.

        The camera with the most frames becomes the *primary*; its frame
        indices drive the timeline.  Secondary cameras are synchronised by
        looking up the frame whose timestamp is closest to the primary's
        current frame timestamp (SHA-28).
        """
        self.release()
        self._buffers = buffers
        self._source = "buffers"
        self._total_frames = max((len(b) for b in buffers.values()), default=0)
        self._current_frame = 0
        # Estimate actual fps from timestamps in the longest buffer
        self._fps = self._estimate_fps_from_buffers(buffers)
        # Determine primary camera (most frames) and cache its timestamps
        self._primary_cam = ""
        self._primary_timestamps = []
        if buffers:
            self._primary_cam = max(buffers, key=lambda k: len(buffers[k]))
            self._primary_timestamps = [
                f.timestamp for f in buffers[self._primary_cam]
            ]
        self._emit_current()

    @staticmethod
    def _estimate_fps_from_buffers(buffers: dict[str, list[BufferedFrame]]) -> float:
        """Compute actual fps from buffered frame timestamps."""
        best: list[BufferedFrame] = []
        for b in buffers.values():
            if len(b) > len(best):
                best = b
        if len(best) < 2:
            return 30.0
        duration = best[-1].timestamp - best[0].timestamp
        if duration <= 0:
            return 30.0
        return (len(best) - 1) / duration

    def load_from_files(self, video_paths: dict[str, str], fps: float = 30.0,
                        frame_timestamps: dict[str, list[float]] | None = None) -> None:
        """Load review data from MP4 video files."""
        self.release()
        self._fps = fps
        self._source = "files"
        try:
            import cv2
        except ImportError:
            return

        max_frames = 0
        for cam_id, path in video_paths.items():
            cap = cv2.VideoCapture(path)
            if cap.isOpened():
                self._captures[cam_id] = cap
                n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                timestamps = (frame_timestamps or {}).get(cam_id, [])
                if (timestamps and len(timestamps) == n
                        and all(isinstance(t, (float, int)) and math.isfinite(t) for t in timestamps)
                        and all(a <= b for a, b in zip(timestamps, timestamps[1:]))):
                    self._file_timestamps[cam_id] = timestamps
                if n > max_frames:
                    max_frames = n
                    self._primary_cam = cam_id
                    detected_fps = cap.get(cv2.CAP_PROP_FPS)
                    if detected_fps > 0:
                        self._fps = detected_fps
        self._primary_timestamps = self._file_timestamps.get(self._primary_cam, [])
        if len(self._primary_timestamps) > 1:
            duration = self._primary_timestamps[-1] - self._primary_timestamps[0]
            if duration > 0:
                self._fps = (len(self._primary_timestamps) - 1) / duration
        self._total_frames = max_frames
        self._current_frame = 0
        self._file_next_frame.clear()
        self._emit_current()

    # -- transport controls ---------------------------------------------------

    def play(self) -> None:
        if self._total_frames == 0:
            return
        self._playing = True
        self._play_start_time = time.monotonic()
        self._play_start_frame = self._current_frame
        interval = max(1, int(1000.0 / (self._fps * self._speed)))
        self._timer.start(interval)

    def pause(self) -> None:
        self._playing = False
        self._timer.stop()

    def toggle_play_pause(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def seek(self, frame_index: int) -> None:
        """Jump to an arbitrary frame (clamped to valid range)."""
        self._current_frame = max(0, min(frame_index, self._total_frames - 1))
        if self._playing:
            # Re-anchor time base so frame skipping stays in sync
            self._play_start_time = time.monotonic()
            self._play_start_frame = self._current_frame
        self._emit_current()

    def step_forward(self) -> None:
        if self._current_frame < self._total_frames - 1:
            self._current_frame += 1
            self._emit_current()

    def step_backward(self) -> None:
        if self._current_frame > 0:
            self._current_frame -= 1
            self._emit_current()

    def set_speed(self, speed: float) -> None:
        if self._playing:
            # Re-anchor time base before changing speed
            self._play_start_time = time.monotonic()
            self._play_start_frame = self._current_frame
        self._speed = max(0.1, speed)
        if self._playing:
            self._timer.setInterval(max(1, int(1000.0 / (self._fps * self._speed))))

    # -- cleanup --------------------------------------------------------------

    def release(self) -> None:
        """Stop timer and release all cv2 captures."""
        self._timer.stop()
        self._playing = False
        for cap in self._captures.values():
            cap.release()
        self._captures.clear()
        self._file_timestamps.clear()
        self._buffers.clear()
        self._file_next_frame.clear()
        self._primary_cam = ""
        self._primary_timestamps = []
        self._total_frames = 0
        self._current_frame = 0
        self._source = ""

    # -- properties -----------------------------------------------------------

    @property
    def total_frames(self) -> int:
        return self._total_frames

    @property
    def current_frame(self) -> int:
        return self._current_frame

    @property
    def current_timestamp(self) -> float | None:
        if self._current_frame < len(self._primary_timestamps):
            return self._primary_timestamps[self._current_frame]
        return None

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def fps(self) -> float:
        return self._fps

    # -- internals ------------------------------------------------------------

    def _on_timer(self) -> None:
        # Time-based advancement: compute target frame from wall-clock elapsed
        elapsed = time.monotonic() - self._play_start_time
        if self._primary_timestamps:
            target_ts = self._primary_timestamps[self._play_start_frame] + elapsed * self._speed
            target = bisect.bisect_right(self._primary_timestamps, target_ts) - 1
        else:
            target = self._play_start_frame + int(elapsed * self._fps * self._speed)
        target = min(target, self._total_frames - 1)

        if target >= self._total_frames - 1:
            self._current_frame = self._total_frames - 1
            self._emit_current()
            self.pause()
            self.playback_finished.emit()
            return

        if target > self._current_frame:
            self._current_frame = target
            self._emit_current()

    def _emit_current(self) -> None:
        frames: list[ReviewFrame] = []

        if self._source == "buffers":
            # Resolve target timestamp from primary camera (SHA-28)
            target_ts: float | None = None
            if (self._primary_timestamps
                    and 0 <= self._current_frame < len(self._primary_timestamps)):
                target_ts = self._primary_timestamps[self._current_frame]

            for cam_id, buf in self._buffers.items():
                bf: BufferedFrame | None = None
                if cam_id == self._primary_cam:
                    # Primary: direct index lookup (always correct)
                    idx = self._current_frame
                    if 0 <= idx < len(buf):
                        bf = buf[idx]
                elif target_ts is not None and buf:
                    # Secondary: timestamp-based nearest-frame lookup
                    bf = self._find_nearest(buf, target_ts)
                if bf is not None:
                    frames.append(ReviewFrame(
                        camera_id=cam_id,
                        image=bf.image,
                        landmarks=bf.landmarks,
                        world_landmarks=bf.world_landmarks,
                    ))

        elif self._source == "files":
            import cv2
            for cam_id, cap in self._captures.items():
                # Only seek when not at the expected sequential position;
                # sequential cap.read() is far cheaper than seek+read for
                # compressed video (H.264) where seek decodes from the
                # nearest keyframe.
                frame_index = self._current_frame
                target_ts = self.current_timestamp
                timestamps = self._file_timestamps.get(cam_id)
                if cam_id != self._primary_cam and target_ts is not None and timestamps:
                    pos = bisect.bisect_left(timestamps, target_ts)
                    candidates = (max(0, pos - 1), min(pos, len(timestamps) - 1))
                    frame_index = min(candidates, key=lambda i: abs(timestamps[i] - target_ts))
                expected = self._file_next_frame.get(cam_id, -1)
                if frame_index != expected:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                ok, frame = cap.read()
                if ok:
                    self._file_next_frame[cam_id] = frame_index + 1
                    frames.append(ReviewFrame(
                        camera_id=cam_id,
                        image=frame,
                        landmarks=None,
                        world_landmarks=None,
                    ))
                else:
                    # Read failed — force re-seek next time
                    self._file_next_frame[cam_id] = -1

        self.frame_changed.emit(frames)
        self.position_changed.emit(self._current_frame, self._total_frames)

    @staticmethod
    def _find_nearest(buf: list[BufferedFrame], target_ts: float) -> BufferedFrame | None:
        """Binary-search *buf* for the frame closest to *target_ts*."""
        import bisect
        if not buf:
            return None
        timestamps = [f.timestamp for f in buf]
        pos = bisect.bisect_left(timestamps, target_ts)
        if pos == 0:
            return buf[0]
        if pos >= len(buf):
            return buf[-1]
        before = timestamps[pos - 1]
        after = timestamps[pos]
        if (target_ts - before) <= (after - target_ts):
            return buf[pos - 1]
        return buf[pos]
