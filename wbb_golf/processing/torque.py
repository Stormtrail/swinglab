"""Rotational torque estimation from diagonal loading asymmetry."""

from dataclasses import dataclass
from math import sqrt

from .cop import CoPSample
from .filters import LowPassFilter
from ..board.base import BOARD_WIDTH, BOARD_LENGTH

# Effective lever arm: half-diagonal of the sensor rectangle in metres
_EFF_ARM = sqrt((BOARD_WIDTH / 2) ** 2 + (BOARD_LENGTH / 2) ** 2) / 1000.0


@dataclass
class TorqueSample:
    """Instantaneous rotational torque estimate."""

    torque_nm: float  # N·m, positive = clockwise from above (backswing)
    timestamp: float


class TorqueCalculator:
    """Estimates rotational torque from diagonal loading asymmetry.

    The diagonal difference ``(TR + BL) - (TL + BR)`` is a well-established
    proxy for free moment (Mz) on a force plate with four vertical load cells.

    Positive torque = clockwise viewed from above (backswing for a right-hander).
    Negative torque = counter-clockwise (downswing / follow-through).

    Applies a low-pass filter to reduce noise.
    """

    def __init__(self, alpha: float = 0.3) -> None:
        self._filter = LowPassFilter(alpha=alpha)

    def update(self, sample: CoPSample) -> TorqueSample:
        """Compute torque for this sample.  Always returns a result."""
        raw = sample.raw
        # Raw sensor values are approximately centinewtons; / 10 ≈ Newtons
        f_tl, f_tr, f_bl, f_br = [
            v / 10.0
            for v in (raw.top_left, raw.top_right, raw.bottom_left, raw.bottom_right)
        ]
        diag_diff_n = (f_tr + f_bl) - (f_tl + f_br)
        raw_torque = diag_diff_n * _EFF_ARM / 2.0
        smoothed = self._filter.update(raw_torque)
        return TorqueSample(torque_nm=smoothed, timestamp=sample.timestamp)

    def reset(self) -> None:
        self._filter.reset()
