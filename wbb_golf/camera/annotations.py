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
