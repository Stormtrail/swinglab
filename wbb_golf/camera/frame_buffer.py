"""Ring buffer for recent camera frames, enabling instant review after recording."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass(slots=True)
class BufferedFrame:
    """A single captured frame with associated pose data."""

    image: np.ndarray            # BGR, always a private copy
    timestamp: float
    frame_index: int             # monotonic counter from recording start
    landmarks: list | None       # normalised 2D landmarks (mediapipe)
    world_landmarks: list | None # 3D world landmarks


class FrameBuffer:
    """Bounded ring buffer that stores the most recent *capacity* frames.

    Default capacity is 900 frames (~30 s at 30 fps).
    """

    def __init__(self, capacity: int = 900) -> None:
        self._capacity = max(1, capacity)
        self._buffer: deque[BufferedFrame] = deque(maxlen=self._capacity)
        self._recording = False
        self._next_index = 0

    # -- recording lifecycle --------------------------------------------------

    def start_recording(self) -> None:
        """Clear the buffer and begin accepting frames."""
        self._buffer.clear()
        self._next_index = 0
        self._recording = True

    def stop_recording(self) -> list[BufferedFrame]:
        """Stop recording and return a snapshot of all buffered frames."""
        self._recording = False
        return list(self._buffer)

    # -- frame operations -----------------------------------------------------

    def push(
        self,
        image: np.ndarray,
        timestamp: float,
        landmarks: list | None = None,
        world_landmarks: list | None = None,
    ) -> None:
        """Append a frame.  The image is copied to prevent external mutation."""
        if not self._recording:
            return
        frame = BufferedFrame(
            image=image.copy(),
            timestamp=timestamp,
            frame_index=self._next_index,
            landmarks=landmarks,
            world_landmarks=world_landmarks,
        )
        self._buffer.append(frame)
        self._next_index += 1

    def get_frame(self, index: int) -> BufferedFrame | None:
        """Return the frame at *index* (monotonic), or ``None``."""
        if not self._buffer:
            return None
        first = self._buffer[0].frame_index
        offset = index - first
        if 0 <= offset < len(self._buffer):
            return self._buffer[offset]
        return None

    def clear(self) -> None:
        self._buffer.clear()
        self._next_index = 0

    # -- properties -----------------------------------------------------------

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def frame_count(self) -> int:
        return len(self._buffer)

    @property
    def is_recording(self) -> bool:
        return self._recording
