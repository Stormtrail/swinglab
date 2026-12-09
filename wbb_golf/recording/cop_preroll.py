"""Rolling pre-roll buffer for CoP data, used by the auto-trigger system."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from ..processing.cop import CoPSample, InvalidCoPSample
from ..processing.compression import CompressionResult
from ..processing.torque import TorqueSample


@dataclass(slots=True)
class CoPBufferedSample:
    """A single CoP sample with associated processing results."""

    sample: CoPSample | InvalidCoPSample
    compression: CompressionResult | None = None
    torque: TorqueSample | None = None
    impact_detected: bool = False


class CoPPreRollBuffer:
    """Bounded ring buffer that always accepts pushes (no start/stop gating).

    Default capacity is 180 samples (~3 s at 60 Hz).
    """

    def __init__(self, capacity: int = 180, duration_s: float | None = None) -> None:
        self._capacity = max(1, capacity)
        self._duration_s = duration_s
        self._buffer: deque[CoPBufferedSample] = deque(maxlen=self._capacity)

    def push(
        self,
        sample: CoPSample | InvalidCoPSample,
        compression: CompressionResult | None = None,
        torque: TorqueSample | None = None,
        impact_detected: bool = False,
    ) -> None:
        self._buffer.append(CoPBufferedSample(sample, compression, torque, impact_detected))
        if self._duration_s is not None:
            cutoff = sample.timestamp - self._duration_s
            while self._buffer and self._buffer[0].sample.timestamp < cutoff:
                self._buffer.popleft()

    def flush(self) -> list[CoPBufferedSample]:
        """Return all buffered samples and clear the buffer."""
        items = list(self._buffer)
        self._buffer.clear()
        return items

    def clear(self) -> None:
        self._buffer.clear()

    @property
    def capacity(self) -> int:
        return self._capacity

    def __len__(self) -> int:
        return len(self._buffer)
