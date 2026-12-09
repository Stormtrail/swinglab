"""Ring buffer for recent camera frames, enabling instant review after recording."""

from __future__ import annotations

import bisect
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
        self._lookup_frames: list[BufferedFrame] | None = None

    # -- recording lifecycle --------------------------------------------------

    def start_recording(self) -> None:
        """Clear the buffer and begin accepting frames."""
        self._buffer.clear()
        self._lookup_frames = None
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
        self._lookup_frames = None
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

    def prepend_preroll(self, frames: list[BufferedFrame]) -> None:
        """Inject pre-roll frames at the start of the recording buffer.

        The pre-roll frames are renumbered so they precede the existing
        buffer contents with a contiguous frame_index sequence.
        """
        if not frames:
            return
        # Renumber: pre-roll gets indices 0..len-1, existing get len..len+N-1
        existing = list(self._buffer)
        offset = len(frames)
        for i, f in enumerate(frames):
            f.frame_index = i
        for f in existing:
            f.frame_index += offset
        # Rebuild with expanded capacity so nothing is dropped
        new_cap = max(self._capacity, len(frames) + len(existing))
        self._buffer = deque(frames + existing, maxlen=new_cap)
        self._lookup_frames = None
        self._next_index = len(self._buffer)

    def get_frame_by_timestamp(self, target_ts: float) -> BufferedFrame | None:
        """Return the frame whose timestamp is closest to *target_ts*.

        Uses binary search on the monotonic timestamp sequence for O(log n)
        lookup, enabling efficient timestamp-based multi-camera synchronisation.
        """
        if not self._buffer:
            return None
        if self._lookup_frames is None:
            self._lookup_frames = list(self._buffer)
        frames = self._lookup_frames
        pos = bisect.bisect_left(frames, target_ts, key=lambda frame: frame.timestamp)
        if pos == 0:
            return frames[0]
        if pos >= len(frames):
            return frames[-1]
        before = frames[pos - 1].timestamp
        after = frames[pos].timestamp
        if (target_ts - before) <= (after - target_ts):
            return frames[pos - 1]
        return frames[pos]

    def clear(self) -> None:
        self._lookup_frames = None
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
