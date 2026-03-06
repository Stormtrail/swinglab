"""Center of Pressure calculation from Wii Balance Board sensor data."""

from dataclasses import dataclass

from ..board.base import SensorReading, BOARD_WIDTH, BOARD_LENGTH


@dataclass
class CoPSample:
    """Computed Center of Pressure plus weight distribution."""
    cop_x: float          # mm, positive = right
    cop_y: float          # mm, positive = front/toes
    total_kg: float       # approximate kg
    pct_left: float       # 0-100
    pct_right: float      # 0-100
    pct_front: float      # 0-100
    pct_back: float       # 0-100
    timestamp: float
    raw: SensorReading
    # Per-foot pressure estimation (left = TL+BL, right = TR+BR)
    left_kg: float = 0.0
    right_kg: float = 0.0
    left_pct_front: float = 0.0   # % of left foot's weight on front sensor
    left_pct_back: float = 0.0
    right_pct_front: float = 0.0  # % of right foot's weight on front sensor
    right_pct_back: float = 0.0


class CoPCalculator:
    """Computes CoP and weight distribution from raw sensor readings."""

    MIN_TOTAL = 50.0  # minimum total load to compute valid CoP

    def compute(self, reading: SensorReading) -> CoPSample | None:
        """Compute CoP from a sensor reading. Returns None if total load is too low."""
        tl = reading.top_left
        tr = reading.top_right
        bl = reading.bottom_left
        br = reading.bottom_right
        total = tl + tr + bl + br

        if total < self.MIN_TOTAL:
            return None

        # CoP in mm relative to board center
        cop_x = (BOARD_WIDTH / 2) * ((tr + br) - (tl + bl)) / total
        cop_y = (BOARD_LENGTH / 2) * ((tl + tr) - (bl + br)) / total

        # Weight distribution percentages
        left = tl + bl
        right = tr + br
        front = tl + tr
        back = bl + br

        # Per-foot front/back balance (guard against division by zero)
        if left > 0:
            left_pct_front = 100.0 * tl / left
            left_pct_back = 100.0 * bl / left
        else:
            left_pct_front = 0.0
            left_pct_back = 0.0

        if right > 0:
            right_pct_front = 100.0 * tr / right
            right_pct_back = 100.0 * br / right
        else:
            right_pct_front = 0.0
            right_pct_back = 0.0

        return CoPSample(
            cop_x=cop_x,
            cop_y=cop_y,
            total_kg=total / 100.0,
            pct_left=100.0 * left / total,
            pct_right=100.0 * right / total,
            pct_front=100.0 * front / total,
            pct_back=100.0 * back / total,
            timestamp=reading.timestamp,
            raw=reading,
            left_kg=left / 100.0,
            right_kg=right / 100.0,
            left_pct_front=left_pct_front,
            left_pct_back=left_pct_back,
            right_pct_front=right_pct_front,
            right_pct_back=right_pct_back,
        )
