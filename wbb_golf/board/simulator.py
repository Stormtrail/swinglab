"""Deterministic synthetic golf swing data for UI and measurement testing."""

import math
import time

from .base import BoardBackend, SensorReading


class SimulatorBackend(BoardBackend):
    """Generate a repeatable, scheduled 100 Hz stream of synthetic sensor loads.

    The baseline profile retains the original constant-load weight shift.
    Other profiles are illustrative force and weight-shift test curves, with
    quiet address, backswing, transition, impact, and settled follow-through.
    They are regression fixtures rather than measured golfer benchmarks.
    """

    SWING_PERIOD = 3.0  # baseline cycle in seconds
    BASE_LOAD = 20.0  # original per-sensor reference load in kg
    SAMPLE_RATE_HZ = 100
    PROFILES = ("baseline", "driver", "iron", "chip", "putt")
    HANDEDNESSES = ("right", "left")

    # (phase, total load / BW, rightward shift, frontward shift)
    _DYNAMIC_KEYFRAMES = (
        (0.00, 1.00, 0.00, 0.05),
        (0.30, 1.00, 0.00, 0.05),
        (0.48, 1.05, 0.40, -0.10),
        (0.58, 0.80, 0.15, -0.02),
        (0.68, 1.65, -0.50, 0.22),
        (0.78, 1.10, -0.55, 0.12),
        (0.90, 1.00, -0.32, 0.05),
        (1.00, 1.00, 0.00, 0.05),
    )
    _PROFILE_AMPLITUDE = {"driver": 1.0, "iron": 0.75, "chip": 0.35, "putt": 0.12}

    def __init__(self, bodyweight_kg: float = 4 * BASE_LOAD,
                 profile: str = "baseline", handedness: str = "right") -> None:
        if not math.isfinite(bodyweight_kg) or bodyweight_kg <= 0:
            raise ValueError("Simulator bodyweight must be positive and finite")
        if profile not in self.PROFILES:
            raise ValueError(f"Unknown simulator profile: {profile}")
        if handedness not in self.HANDEDNESSES:
            raise ValueError(f"Unknown simulator handedness: {handedness}")
        self.bodyweight_kg = bodyweight_kg
        self.profile = profile
        self.handedness = handedness
        self._period = self.SWING_PERIOD if profile == "baseline" else 4.0
        self._samples_per_cycle = round(self._period * self.SAMPLE_RATE_HZ)
        self._running = False
        self._start_time = 0.0
        self._next_sample = 0

    def open(self) -> None:
        self._running = True
        self._start_time = time.monotonic()
        self._next_sample = 0

    def close(self) -> None:
        self._running = False

    @property
    def is_open(self) -> bool:
        return self._running

    def read(self) -> SensorReading | None:
        if not self._running:
            return None
        # Sample on a fixed grid. A delayed GUI poll drains due samples in
        # order; poll timing and absolute clock origin do not change the loads.
        timestamp = self._start_time + self._next_sample / self.SAMPLE_RATE_HZ
        if timestamp > time.monotonic() + 1e-9:
            return None
        sample = self.reading_at(self._next_sample, timestamp)
        self._next_sample += 1
        return sample

    def reading_at(self, index: int, timestamp: float | None = None) -> SensorReading:
        """Deterministic, side-effect-free sample for synchronized previews."""
        if timestamp is None:
            timestamp = index / self.SAMPLE_RATE_HZ
        phase = (index % self._samples_per_cycle) / self._samples_per_cycle

        if self.profile == "baseline":
            # Preserve the original periodic pressure-shift shape and scale.
            ratio = 1.0
            lr_shift = 0.35 * math.sin(2 * math.pi * (phase - 0.05))
            fb_shift = 0.15 * math.sin(2 * math.pi * (phase + 0.1)) + 0.05
            # Phase-based harmonics repeat exactly each cycle.
            lr_shift += 0.02 * math.sin(16 * math.pi * phase)
            lr_shift += 0.01 * math.sin(44 * math.pi * phase)
        else:
            ratio, lr_shift, fb_shift = self._dynamic_load(phase)

        if self.handedness == "left":
            lr_shift = -lr_shift

        base = self.bodyweight_kg * ratio / 4
        return SensorReading(
            top_left=base * (1 - lr_shift) * (1 + fb_shift),
            top_right=base * (1 + lr_shift) * (1 + fb_shift),
            bottom_left=base * (1 - lr_shift) * (1 - fb_shift),
            bottom_right=base * (1 + lr_shift) * (1 - fb_shift),
            timestamp=timestamp,
        )

    def _dynamic_load(self, phase: float) -> tuple[float, float, float]:
        amplitude = self._PROFILE_AMPLITUDE[self.profile]
        for left, right in zip(self._DYNAMIC_KEYFRAMES, self._DYNAMIC_KEYFRAMES[1:]):
            if phase <= right[0]:
                progress = (phase - left[0]) / (right[0] - left[0])
                # Smooth interpolation keeps the synthetic load continuous.
                blend = (1 - math.cos(math.pi * progress)) / 2
                ratio = left[1] + blend * (right[1] - left[1])
                lr = left[2] + blend * (right[2] - left[2])
                fb = left[3] + blend * (right[3] - left[3])
                return 1 + amplitude * (ratio - 1), amplitude * lr, 0.05 + amplitude * (fb - 0.05)
        raise ValueError("Simulator phase must be within the configured cycle")
