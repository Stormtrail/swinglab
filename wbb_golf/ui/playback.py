"""Playback controller for replaying recorded CSV data."""

from dataclasses import replace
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
            # Map to the playback clock while preserving relative sample
            # timing, even when multiple samples are drained on one UI tick.
            return replace(sample, timestamp=self._start_wall + elapsed_data / self._speed)
        return None
