"""Base types and abstract backend for Wii Balance Board data."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import time


# Board physical dimensions in mm
BOARD_WIDTH = 433.0   # left-right
BOARD_LENGTH = 238.0  # front-back


@dataclass
class SensorReading:
    """Raw reading from the 4 load cells, plus timestamp."""
    top_left: float
    top_right: float
    bottom_left: float
    bottom_right: float
    timestamp: float  # time.monotonic()

    @property
    def total(self) -> float:
        return self.top_left + self.top_right + self.bottom_left + self.bottom_right

    @property
    def total_kg(self) -> float:
        """Approximate kg — hid-wiimote outputs ~centinewtons, /100 ≈ kg."""
        return self.total / 100.0


class BoardBackend(ABC):
    """Abstract interface for balance board data sources."""

    @abstractmethod
    def open(self) -> None:
        """Initialize the connection / data source."""

    @abstractmethod
    def close(self) -> None:
        """Clean up resources."""

    @abstractmethod
    def read(self) -> SensorReading | None:
        """Non-blocking read. Returns a SensorReading if new data is available, else None."""

    @property
    @abstractmethod
    def is_open(self) -> bool:
        """Whether the backend is currently active."""
