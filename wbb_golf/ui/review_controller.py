"""Frame-accurate review playback engine with its own QTimer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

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

    frame_changed = pyqtSignal(list)          # list[ReviewFrame]
    playback_finished = pyqtSignal()
    position_changed = pyqtSignal(int, int)   # (current_frame, total_frames)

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

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_timer)

    # -- loading --------------------------------------------------------------

    def load_from_buffers(self, buffers: dict[str, list[BufferedFrame]]) -> None:
        """Load review data from in-memory frame buffers."""
        self.release()
        self._buffers = buffers
        self._source = "buffers"
        self._total_frames = max((len(b) for b in buffers.values()), default=0)
        self._current_frame = 0
        # Estimate actual fps from timestamps in the longest buffer
        self._fps = self._estimate_fps_from_buffers(buffers)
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

    def load_from_files(self, video_paths: dict[str, str], fps: float = 30.0) -> None:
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
                if n > max_frames:
                    max_frames = n
                detected_fps = cap.get(cv2.CAP_PROP_FPS)
                if detected_fps > 0:
                    self._fps = detected_fps
        self._total_frames = max_frames
        self._current_frame = 0
        self._emit_current()

    # -- transport controls ---------------------------------------------------

    def play(self) -> None:
        if self._total_frames == 0:
            return
        self._playing = True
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
        self._buffers.clear()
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
    def is_playing(self) -> bool:
        return self._playing

    @property
    def fps(self) -> float:
        return self._fps

    # -- internals ------------------------------------------------------------

    def _on_timer(self) -> None:
        if self._current_frame >= self._total_frames - 1:
            self.pause()
            self.playback_finished.emit()
            return
        self._current_frame += 1
        self._emit_current()

    def _emit_current(self) -> None:
        frames: list[ReviewFrame] = []

        if self._source == "buffers":
            for cam_id, buf in self._buffers.items():
                idx = self._current_frame
                if 0 <= idx < len(buf):
                    bf = buf[idx]
                    frames.append(ReviewFrame(
                        camera_id=cam_id,
                        image=bf.image,
                        landmarks=bf.landmarks,
                        world_landmarks=bf.world_landmarks,
                    ))

        elif self._source == "files":
            import cv2
            for cam_id, cap in self._captures.items():
                cap.set(cv2.CAP_PROP_POS_FRAMES, self._current_frame)
                ok, frame = cap.read()
                if ok:
                    frames.append(ReviewFrame(
                        camera_id=cam_id,
                        image=frame,
                        landmarks=None,
                        world_landmarks=None,
                    ))

        self.frame_changed.emit(frames)
        self.position_changed.emit(self._current_frame, self._total_frames)
