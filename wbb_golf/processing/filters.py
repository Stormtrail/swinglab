"""Signal filters for smoothing balance board data."""


class LowPassFilter:
    """Simple first-order IIR low-pass filter.

    y[n] = alpha * x[n] + (1 - alpha) * y[n-1]

    Higher alpha = less smoothing (more responsive).
    For 100 Hz input, alpha ~0.1 gives ~1.6 Hz cutoff.
    """

    def __init__(self, alpha: float = 0.1) -> None:
        self.alpha = alpha
        self._value: float | None = None

    def update(self, x: float) -> float:
        if self._value is None:
            self._value = x
        else:
            self._value = self.alpha * x + (1.0 - self.alpha) * self._value
        return self._value

    def reset(self) -> None:
        self._value = None

    @property
    def value(self) -> float | None:
        return self._value


class MovingAverage:
    """Simple moving average over a fixed window."""

    def __init__(self, window: int = 10) -> None:
        self._window = window
        self._buf: list[float] = []

    def update(self, x: float) -> float:
        self._buf.append(x)
        if len(self._buf) > self._window:
            self._buf.pop(0)
        return sum(self._buf) / len(self._buf)

    def reset(self) -> None:
        self._buf.clear()
