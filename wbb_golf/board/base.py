"""Base types and abstract backend for Wii Balance Board data."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from enum import Enum
import time
import math


# Board physical dimensions in mm (landscape orientation)
BOARD_WIDTH = 433.0   # left-right
BOARD_LENGTH = 238.0  # front-back
TARE_MAX_UNLOADED_KG = 5.0  # conservative safety gate, not a sensor noise threshold


class BoardOrientation(Enum):
    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"


def get_board_dimensions(
    orientation: BoardOrientation = BoardOrientation.LANDSCAPE,
) -> tuple[float, float]:
    """Return (width_lr, length_fb) in mm for the given orientation."""
    if orientation == BoardOrientation.PORTRAIT:
        return BOARD_LENGTH, BOARD_WIDTH
    return BOARD_WIDTH, BOARD_LENGTH


def remap_for_orientation(
    reading: "SensorReading", orientation: BoardOrientation,
) -> "SensorReading":
    """Remap sensor values for a rotated board. Landscape is identity.

    For 90-degree clockwise rotation (portrait):
      Physical left edge becomes front, right edge becomes back.
    """
    if orientation == BoardOrientation.LANDSCAPE:
        return reading
    return replace(reading,
        top_left=reading.bottom_left,
        top_right=reading.top_left,
        bottom_left=reading.bottom_right,
        bottom_right=reading.top_right,
        timestamp=reading.timestamp,
    )


@dataclass
class SensorReading:
    """Raw reading from the 4 load cells, plus timestamp."""
    top_left: float
    top_right: float
    bottom_left: float
    bottom_right: float
    timestamp: float  # host monotonic seconds
    left_timestamp: float | None = None
    right_timestamp: float | None = None
    device_timestamp_us: int | None = None
    # Native board corner order TL, TR, BL, BR, before orientation/software tare.
    left_cells_kg: tuple[float, ...] | None = None
    right_cells_kg: tuple[float, ...] | None = None
    source_counts: tuple[int, ...] | None = None
    left_counts: tuple[int, ...] | None = None
    right_counts: tuple[int, ...] | None = None
    pre_tare_cells_kg: tuple[float, ...] | None = None

    @property
    def corners(self):
        return (self.top_left, self.top_right, self.bottom_left, self.bottom_right)

    @property
    def total(self) -> float:
        return self.top_left + self.top_right + self.bottom_left + self.bottom_right

    @property
    def total_kg(self) -> float:
        """Total weight in kg (sum of all 4 calibrated sensors)."""
        return self.total


def is_unloaded_for_tare(reading: SensorReading) -> bool:
    """Reject loaded/nonfinite samples rather than silently zero a golfer."""
    values = (reading.top_left, reading.top_right, reading.bottom_left, reading.bottom_right)
    return math.isfinite(reading.timestamp) and all(math.isfinite(v) for v in values) and sum(abs(v) for v in values) < TARE_MAX_UNLOADED_KG


@dataclass
class TareOffsets:
    """Per-sensor tare offsets to zero out resting values."""
    top_left: float = 0.0
    top_right: float = 0.0
    bottom_left: float = 0.0
    bottom_right: float = 0.0

    def apply(self, reading: SensorReading) -> SensorReading:
        """Return a new SensorReading with tare offsets subtracted.

        Values are clamped to zero — negative weight is physically impossible
        and unclamped negatives cause asymmetric zeroing that produces phantom
        pressure readings on one side of the board (see SHA-36).
        """
        return replace(reading,
            pre_tare_cells_kg=reading.pre_tare_cells_kg or reading.corners,
            top_left=max(0.0, reading.top_left - self.top_left),
            top_right=max(0.0, reading.top_right - self.top_right),
            bottom_left=max(0.0, reading.bottom_left - self.bottom_left),
            bottom_right=max(0.0, reading.bottom_right - self.bottom_right),
            timestamp=reading.timestamp,
        )

    @classmethod
    def from_readings(cls, readings: list[SensorReading]) -> "TareOffsets":
        """Average multiple readings to compute stable tare offsets."""
        n = len(readings)
        if n == 0:
            return cls()
        return cls(
            top_left=sum(r.top_left for r in readings) / n,
            top_right=sum(r.top_right for r in readings) / n,
            bottom_left=sum(r.bottom_left for r in readings) / n,
            bottom_right=sum(r.bottom_right for r in readings) / n,
        )


class BoardBackend(ABC):
    """Abstract interface for balance board data sources."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

    @abstractmethod
    def open(self) -> None:
        """Initialize the connection / data source."""

    @abstractmethod
    def close(self) -> None:
        """Clean up resources."""

    def shutdown(self) -> None:
        """Power off the board hardware. Default: just close."""
        self.close()

    @abstractmethod
    def read(self) -> SensorReading | None:
        """Non-blocking read. Returns a SensorReading if new data is available, else None."""

    @property
    @abstractmethod
    def is_open(self) -> bool:
        """Whether the backend is currently active."""
