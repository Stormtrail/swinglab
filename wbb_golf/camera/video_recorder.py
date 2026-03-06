"""Video recorder wrapping cv2.VideoWriter (optional dependency)."""

from __future__ import annotations

import os

import numpy as np


class VideoRecorder:
    """Records BGR frames to an MP4 file.

    All cv2 usage is inside methods so the module can be imported even
    when opencv-python is not installed.
    """

    def __init__(self, data_dir: str, fps: float = 30.0) -> None:
        self._data_dir = data_dir
        self._fps = fps
        self._writer = None
        self._path: str | None = None

    def start(self, timestamp_tag: str) -> str:
        """Open a new video file and return its path."""
        import cv2

        os.makedirs(self._data_dir, exist_ok=True)
        self._path = os.path.join(self._data_dir, f"swing_{timestamp_tag}.mp4")
        # Writer is lazily initialised on first write() so we know the frame size
        self._writer = None
        self._fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        return self._path

    def write(self, frame: np.ndarray) -> None:
        """Append a BGR frame to the video file."""
        if self._path is None:
            return
        import cv2

        if self._writer is None:
            h, w = frame.shape[:2]
            self._writer = cv2.VideoWriter(self._path, self._fourcc, self._fps, (w, h))
        self._writer.write(frame)

    def stop(self) -> str | None:
        """Release the writer and return the file path."""
        if self._writer is not None:
            self._writer.release()
            self._writer = None
        path = self._path
        self._path = None
        return path
