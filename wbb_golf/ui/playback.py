"""Playback controller for replaying recorded CSV data."""

import time

from ..processing.cop import CoPSample, InvalidCoPSample


class PlaybackController:
    """Replays a list of CoPSamples in real-time (or at adjustable speed)."""

    def __init__(self, samples: list[CoPSample | InvalidCoPSample], speed: float = 1.0) -> None:
        self._samples = samples
        self._speed = speed
        self._index = 0
        self._start_wall: float = 0.0
        self._start_data: float = 0.0
        self._running = False

    def start(self) -> None:
        if not self._samples:
            return
        self._index = 0
        self._start_wall = time.monotonic()
        self._start_data = self._samples[0].timestamp
        self._running = True

    def stop(self) -> None:
        self._running = False

    @property
    def finished(self) -> bool:
        return self._index >= len(self._samples)

    def read(self) -> CoPSample | InvalidCoPSample | None:
        """Return the next sample if enough wall-clock time has elapsed, else None."""
        if not self._running or self.finished:
            return None

        elapsed_wall = (time.monotonic() - self._start_wall) * self._speed
        sample = self._samples[self._index]
        elapsed_data = sample.timestamp - self._start_data

        if elapsed_wall >= elapsed_data:
            self._index += 1
            # An invalid row consumes its recorded time slot, but cannot
            # contribute position, velocity or other derived swing metrics.
            if isinstance(sample, InvalidCoPSample):
                return sample
            # Restamp to current time so trail rendering works
            return CoPSample(
                cop_x=sample.cop_x,
                cop_y=sample.cop_y,
                total_kg=sample.total_kg,
                pct_left=sample.pct_left,
                pct_right=sample.pct_right,
                pct_front=sample.pct_front,
                pct_back=sample.pct_back,
                timestamp=time.monotonic(),
                raw=sample.raw,
                left_kg=sample.left_kg,
                right_kg=sample.right_kg,
                left_pct_front=sample.left_pct_front,
                left_pct_back=sample.left_pct_back,
                right_pct_front=sample.right_pct_front,
                right_pct_back=sample.right_pct_back,
            )
        return None
