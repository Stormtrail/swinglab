"""Dual Wii Balance Board backend -- two WBBs as left/right foot plates."""

import math

from .base import BoardBackend, BoardOrientation, SensorReading, remap_for_orientation
from .serial_backend import DualPlateReading


class DualWbbBackend(BoardBackend):
    """Merges two single-WBB backends into a dual-plate system.

    Each sub-backend reads one physical Wii Balance Board.
    The left/right assignment is determined externally (e.g. via
    BoardAssignDialog) before constructing this backend.
    """

    DEFAULT_MAX_SKEW_S = 0.05  # provisional host-receipt pairing tolerance

    def __init__(self, left: BoardBackend, right: BoardBackend,
                 max_skew_s: float = DEFAULT_MAX_SKEW_S) -> None:
        if not math.isfinite(max_skew_s) or max_skew_s < 0:
            raise ValueError("Pairing skew must be finite and nonnegative")
        self.max_skew_s = max_skew_s
        self._left = left
        self._right = right
        self._last_dual: DualPlateReading | None = None
        self._left_reading: SensorReading | None = None
        self._right_reading: SensorReading | None = None
        self._orientation = BoardOrientation.LANDSCAPE
        self._last_left_timestamp = -math.inf
        self._last_right_timestamp = -math.inf
        self.dropped_left = 0
        self.dropped_right = 0

    @property
    def orientation(self) -> BoardOrientation:
        return self._orientation

    @orientation.setter
    def orientation(self, value: BoardOrientation) -> None:
        self._orientation = value

    def _reset_pairing(self) -> None:
        self._left_reading = self._right_reading = self._last_dual = None
        self._last_left_timestamp = self._last_right_timestamp = -math.inf
        self.dropped_left = self.dropped_right = 0

    def open(self) -> None:
        self._reset_pairing()
        if not self._left.is_open:
            self._left.open()
        if not self._right.is_open:
            self._right.open()

    def close(self) -> None:
        self._left.close()
        self._right.close()
        self._reset_pairing()

    def shutdown(self) -> None:
        """Power off both boards."""
        self._left.shutdown()
        self._right.shutdown()
        self._reset_pairing()

    @property
    def is_open(self) -> bool:
        return self._left.is_open and self._right.is_open

    def read(self) -> SensorReading | None:
        """Non-blocking read merging both boards.

        Uses the same mapping as SerialBackend.read():
          top_left     = left foot front (TL+TR of left board)
          bottom_left  = left foot back  (BL+BR of left board)
          top_right    = right foot front (TL+TR of right board)
          bottom_right = right foot back  (BL+BR of right board)
        """
        # Pair each reading at most once. Keep the newer unmatched reading
        # when the other board falls outside the provisional skew tolerance.
        for _ in range(10):
            if self._left_reading is None:
                reading = self._left.read()
                if reading is not None:
                    if math.isfinite(reading.timestamp) and reading.timestamp > self._last_left_timestamp:
                        self._left_reading = reading
                        self._last_left_timestamp = reading.timestamp
                    else:
                        self.dropped_left += 1
            if self._right_reading is None:
                reading = self._right.read()
                if reading is not None:
                    if math.isfinite(reading.timestamp) and reading.timestamp > self._last_right_timestamp:
                        self._right_reading = reading
                        self._last_right_timestamp = reading.timestamp
                    else:
                        self.dropped_right += 1
            if self._left_reading is None or self._right_reading is None:
                return None
            left, right = self._left_reading, self._right_reading
            if abs(left.timestamp - right.timestamp) <= self.max_skew_s:
                self._left_reading = self._right_reading = None
                break
            if left.timestamp < right.timestamp:
                self._left_reading = None
                self.dropped_left += 1
            else:
                self._right_reading = None
                self.dropped_right += 1
        else:
            return None

        # Host receipt timestamps are not hardware-synchronized device times.
        now = max(left.timestamp, right.timestamp)

        self._last_dual = DualPlateReading(
            left=left,
            right=right,
            left_beam_raw=0,
            right_beam_raw=0,
            timestamp=now,
            device_timestamp_us=None,
        )

        # Remap each plate individually for orientation BEFORE combining.
        # Applying remap to the combined view would scramble the left/right
        # foot axis into front/back.
        if self._orientation != BoardOrientation.LANDSCAPE:
            left = remap_for_orientation(left, self._orientation)
            right = remap_for_orientation(right, self._orientation)

        return SensorReading(
            top_left=left.top_left + left.top_right,
            bottom_left=left.bottom_left + left.bottom_right,
            top_right=right.top_left + right.top_right,
            bottom_right=right.bottom_left + right.bottom_right,
            timestamp=now, left_timestamp=left.timestamp, right_timestamp=right.timestamp,
        )

    @property
    def last_dual_reading(self) -> DualPlateReading | None:
        return self._last_dual
