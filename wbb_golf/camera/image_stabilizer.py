"""Image stabilization by locking the view to a tracked body landmark."""

from __future__ import annotations

from enum import Enum


class StabilizationAnchor(Enum):
    """Selectable body anchor presets."""

    MID_HIP = "mid_hip"
    MID_SHOULDER = "mid_shoulder"
    NOSE = "nose"


# MediaPipe landmark indices for each anchor.
# Pairs are averaged; single-element tuples use one point.
ANCHOR_INDICES: dict[StabilizationAnchor, tuple[int, ...]] = {
    StabilizationAnchor.MID_HIP: (23, 24),       # left hip, right hip
    StabilizationAnchor.MID_SHOULDER: (11, 12),   # left shoulder, right shoulder
    StabilizationAnchor.NOSE: (0,),               # nose tip
}

_VIS_THRESHOLD = 0.5


class ImageStabilizer:
    """Per-frame stabilization offset from a tracked body landmark.

    Computes a translation offset in normalised (0-1) video coordinates that
    keeps the chosen anchor point stationary on screen.  The first frame with
    visible landmarks becomes the reference; subsequent frames return the
    delta needed to re-centre the anchor to that reference position.

    An exponential moving average (EMA) filter suppresses jitter from noisy
    pose detections.
    """

    def __init__(
        self,
        anchor: StabilizationAnchor = StabilizationAnchor.MID_HIP,
        smoothing: float = 0.3,
    ) -> None:
        self._anchor = anchor
        self._indices = ANCHOR_INDICES[anchor]
        self._smoothing = max(0.0, min(0.99, smoothing))
        self._ref_pos: tuple[float, float] | None = None
        self._smooth_offset: tuple[float, float] = (0.0, 0.0)

    # -- public API --

    def update(self, landmarks: list | None) -> tuple[float, float]:
        """Compute stabilization offset for the current frame.

        Parameters
        ----------
        landmarks:
            Normalised pose landmarks (MediaPipe format) or *None* if no
            pose was detected.

        Returns
        -------
        (dx, dy) in normalised [0, 1] coordinates.  Apply by shifting the
        rendered frame by ``(dx * frame_width, dy * frame_height)`` pixels.
        """
        pos = self._extract_anchor(landmarks)

        if pos is None:
            # Hold last value when landmarks are unavailable.
            return self._smooth_offset

        if self._ref_pos is None:
            self._ref_pos = pos
            return (0.0, 0.0)

        raw_dx = self._ref_pos[0] - pos[0]
        raw_dy = self._ref_pos[1] - pos[1]

        alpha = self._smoothing
        self._smooth_offset = (
            (1 - alpha) * raw_dx + alpha * self._smooth_offset[0],
            (1 - alpha) * raw_dy + alpha * self._smooth_offset[1],
        )
        return self._smooth_offset

    def reset(self) -> None:
        """Clear reference — the next visible frame becomes the new baseline."""
        self._ref_pos = None
        self._smooth_offset = (0.0, 0.0)

    @property
    def anchor(self) -> StabilizationAnchor:
        return self._anchor

    @property
    def has_reference(self) -> bool:
        return self._ref_pos is not None

    # -- internals --

    def _extract_anchor(
        self, landmarks: list | None,
    ) -> tuple[float, float] | None:
        """Return (cx, cy) centroid of visible anchor landmarks, or None."""
        if landmarks is None:
            return None

        xs: list[float] = []
        ys: list[float] = []
        for idx in self._indices:
            if idx >= len(landmarks):
                continue
            lm = landmarks[idx]
            if lm.visibility > _VIS_THRESHOLD:
                xs.append(lm.x)
                ys.append(lm.y)

        if not xs:
            return None

        return (sum(xs) / len(xs), sum(ys) / len(ys))
