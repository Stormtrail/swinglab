"""Dual Wii Balance Board backend -- two WBBs as left/right foot plates."""

import math
import time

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
        self._reset_diagnostics()

    def _reset_diagnostics(self):
        self._seen = {"left": 0, "right": 0}
        self._fresh = {"left": 0, "right": 0}
        self._first = {"left": None, "right": None}
        self._last = {"left": None, "right": None}
        self._duplicate = {"left": 0, "right": 0}
        self._pairs = 0
        self._skew_sum = 0.0
        self._skew_max = 0.0
        self._skew_rejected = 0
        self._interrupted = 0
        self._previous_open = None

    def _observe(self, side, reading, fresh):
        self._seen[side] += 1
        if not fresh:
            self._duplicate[side] += 1
            return
        self._fresh[side] += 1
        if self._first[side] is None:
            self._first[side] = reading.timestamp
        self._last[side] = reading.timestamp

    def diagnostics(self):
        now = time.monotonic()
        result = {"pair_tolerance_s": self.max_skew_s, "accepted_pairs": self._pairs,
                  "rejected_for_skew": self._skew_rejected,
                  "mean_pair_skew_s": self._skew_sum / self._pairs if self._pairs else None,
                  "max_pair_skew_s": self._skew_max if self._pairs else None}
        opened = bool(self.is_open)
        if self._previous_open is True and not opened:
            self._interrupted += 1
        self._previous_open = opened
        result["connection_interruptions_observed"] = self._interrupted
        for side, source in (("left", self._left), ("right", self._right)):
            start, end = self._first[side], self._last[side]
            result[side] = {"readings_received": self._seen[side],
                            "fresh_timestamps": self._fresh[side],
                            "duplicate_or_invalid_timestamps": self._duplicate[side],
                            "dropped": getattr(self, "dropped_" + side),
                            "host_rate_hz": (self._fresh[side]-1)/(end-start) if start is not None and end > start else None,
                            "last_host_timestamp": end,
                            "seconds_since_last": max(0.0, now-end) if end is not None else None,
                            "open": bool(source.is_open),
                            "factory_calibration_present": getattr(source, "_calibration", None) is not None if type(source).__name__ == "HidBackend" else None}
        return result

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
                    fresh = math.isfinite(reading.timestamp) and reading.timestamp > self._last_left_timestamp
                    self._observe("left", reading, fresh)
                    if fresh:
                        self._left_reading = reading
                        self._last_left_timestamp = reading.timestamp
                    else:
                        self.dropped_left += 1
            if self._right_reading is None:
                reading = self._right.read()
                if reading is not None:
                    fresh = math.isfinite(reading.timestamp) and reading.timestamp > self._last_right_timestamp
                    self._observe("right", reading, fresh)
                    if fresh:
                        self._right_reading = reading
                        self._last_right_timestamp = reading.timestamp
                    else:
                        self.dropped_right += 1
            if self._left_reading is None or self._right_reading is None:
                return None
            left, right = self._left_reading, self._right_reading
            if abs(left.timestamp - right.timestamp) <= self.max_skew_s:
                self._left_reading = self._right_reading = None
                self._pairs += 1
                skew = abs(left.timestamp - right.timestamp)
                self._skew_sum += skew
                self._skew_max = max(self._skew_max, skew)
                break
            self._skew_rejected += 1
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
            left_cells_kg=self._last_dual.left.corners, right_cells_kg=self._last_dual.right.corners,
            left_counts=self._last_dual.left.source_counts, right_counts=self._last_dual.right.source_counts,
        )

    @property
    def last_dual_reading(self) -> DualPlateReading | None:
        return self._last_dual
