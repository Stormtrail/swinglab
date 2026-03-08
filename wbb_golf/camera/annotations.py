"""Annotation data model for telestration drawing overlay.

Pure dataclasses with normalized (0-1) coordinates — no Qt dependency.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

NormPoint = tuple[float, float]  # (x, y) in [0, 1] relative to video frame


class DrawTool(Enum):
    LINE = "line"
    CIRCLE = "circle"
    FREEHAND = "freehand"


@dataclass
class Annotation:
    """A single drawn annotation in normalized coordinates."""

    tool: DrawTool
    color: str  # hex, e.g. "#ff0000"
    width: float  # pen width at reference 640px frame width
    points: list[NormPoint] = field(default_factory=list)
    # LINE: [(x0,y0), (x1,y1)]
    # CIRCLE: [(cx,cy), (edge_x,edge_y)]
    # FREEHAND: [(x0,y0), ..., (xN,yN)]


# MediaPipe landmark indices for club head extrapolation
LEFT_WRIST = 15
LEFT_HAND = 19
RIGHT_WRIST = 16
RIGHT_HAND = 20


def extrapolate_club_head(
    wrist_x: float, wrist_y: float,
    hand_x: float, hand_y: float,
    extension_factor: float = 2.5,
) -> NormPoint:
    """Extend the wrist→hand vector to approximate club head position.

    Returns normalized (x, y).
    """
    dx = hand_x - wrist_x
    dy = hand_y - wrist_y
    return (hand_x + dx * extension_factor, hand_y + dy * extension_factor)


class ClubHeadTrailStore:
    """Stores left and right club-head trail points across frames.

    Points auto-expire after ``max_points`` to prevent unbounded growth.
    The renderer can use the point index (0 = oldest, N-1 = newest) to
    fade alpha from transparent to opaque.
    """

    DEFAULT_MAX_POINTS = 90  # ~3 seconds at 30 fps

    def __init__(self, extension_factor: float = 2.5,
                 max_points: int = DEFAULT_MAX_POINTS) -> None:
        self._extension_factor = extension_factor
        self._max_points = max_points
        self._left: list[NormPoint] = []
        self._right: list[NormPoint] = []

    def push_from_landmarks(self, landmarks) -> None:
        """Extract wrist/hand landmarks, extrapolate, and append to trails."""
        if not landmarks or len(landmarks) < 21:
            return

        lw = landmarks[LEFT_WRIST]
        lh = landmarks[LEFT_HAND]
        if lw.visibility > 0.5 and lh.visibility > 0.5:
            pt = extrapolate_club_head(
                lw.x, lw.y, lh.x, lh.y, self._extension_factor,
            )
            self._left.append(pt)
            if len(self._left) > self._max_points:
                self._left = self._left[-self._max_points:]

        rw = landmarks[RIGHT_WRIST]
        rh = landmarks[RIGHT_HAND]
        if rw.visibility > 0.5 and rh.visibility > 0.5:
            pt = extrapolate_club_head(
                rw.x, rw.y, rh.x, rh.y, self._extension_factor,
            )
            self._right.append(pt)
            if len(self._right) > self._max_points:
                self._right = self._right[-self._max_points:]

    def clear(self) -> None:
        self._left.clear()
        self._right.clear()

    @property
    def max_points(self) -> int:
        return self._max_points

    @max_points.setter
    def max_points(self, value: int) -> None:
        self._max_points = max(1, value)
        if len(self._left) > self._max_points:
            self._left = self._left[-self._max_points:]
        if len(self._right) > self._max_points:
            self._right = self._right[-self._max_points:]

    @property
    def left_trail(self) -> list[NormPoint]:
        return list(self._left)

    @property
    def right_trail(self) -> list[NormPoint]:
        return list(self._right)

    @property
    def point_count(self) -> int:
        return len(self._left) + len(self._right)


class AnnotationStore:
    """Manages a stack of annotations with undo support."""

    def __init__(self) -> None:
        self._annotations: list[Annotation] = []

    def add(self, annotation: Annotation) -> None:
        self._annotations.append(annotation)

    def undo(self) -> Annotation | None:
        """Remove and return the last annotation, or None if empty."""
        if self._annotations:
            return self._annotations.pop()
        return None

    def clear(self) -> None:
        self._annotations.clear()

    @property
    def annotations(self) -> list[Annotation]:
        """Return a copy of the annotation list."""
        return list(self._annotations)
