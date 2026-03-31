"""Spatial calibration: pixel-to-real-world distance conversion.

Pure dataclass with no Qt dependency.  The user marks two endpoints of a
reference object with known real-world length, and the calibration
computes a scale factor that converts pixel distances to millimetres.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .annotations import NormPoint


@dataclass
class SpatialCalibration:
    """Stores a two-point reference calibration for one camera.

    *point_a* and *point_b* are in normalised (0-1) video coordinates.
    *known_distance_mm* is the real-world distance between them.
    *frame_width* / *frame_height* are the pixel dimensions of the video
    frame at the time of calibration.
    """

    point_a: NormPoint
    point_b: NormPoint
    known_distance_mm: float
    frame_width: int
    frame_height: int

    # -- derived helpers ------------------------------------------------

    @property
    def reference_pixel_distance(self) -> float:
        """Euclidean distance between the two reference points in pixels."""
        dx = (self.point_b[0] - self.point_a[0]) * self.frame_width
        dy = (self.point_b[1] - self.point_a[1]) * self.frame_height
        return math.hypot(dx, dy)

    @property
    def mm_per_pixel(self) -> float:
        """Scale factor: real-world mm per pixel."""
        px = self.reference_pixel_distance
        if px <= 0:
            return 0.0
        return self.known_distance_mm / px

    def norm_distance_to_mm(
        self,
        a: NormPoint,
        b: NormPoint,
    ) -> float:
        """Convert the distance between two normalised points to mm."""
        dx = (b[0] - a[0]) * self.frame_width
        dy = (b[1] - a[1]) * self.frame_height
        return math.hypot(dx, dy) * self.mm_per_pixel

    # -- serialisation --------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "point_a": list(self.point_a),
            "point_b": list(self.point_b),
            "known_distance_mm": self.known_distance_mm,
            "frame_width": self.frame_width,
            "frame_height": self.frame_height,
        }

    @classmethod
    def from_dict(cls, d: dict) -> SpatialCalibration:
        return cls(
            point_a=tuple(d["point_a"]),
            point_b=tuple(d["point_b"]),
            known_distance_mm=d["known_distance_mm"],
            frame_width=d["frame_width"],
            frame_height=d["frame_height"],
        )
