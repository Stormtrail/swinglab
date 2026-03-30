"""KVA (Kinovea Video Analysis) XML writer for annotation export.

Writes SwingLab annotations and club-head trails into Kinovea's .kva XML
format so they can be loaded as overlays in Kinovea's video player.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..camera.annotations import Annotation, ClubHeadTrailStore, NormPoint

_KVA_FORMAT_VERSION = "2.0"
_PRODUCER = "SwingLab"


def _norm_to_pixel(pt: NormPoint, width: int, height: int) -> tuple[int, int]:
    """Convert normalized (0-1) coordinates to pixel coordinates."""
    return int(pt[0] * width + 0.5), int(pt[1] * height + 0.5)


def _color_hex_to_argb(hex_color: str) -> str:
    """Convert '#RRGGBB' to Kinovea ARGB string 'AARRGGBB'."""
    c = hex_color.lstrip("#")
    if len(c) == 6:
        return f"FF{c.upper()}"
    return c.upper()


class KVAWriter:
    """Writes annotations and trails to a .kva XML file."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def write(
        self,
        annotations: list[Annotation],
        trail_store: ClubHeadTrailStore | None,
        timestamp_tag: str,
        camera_suffix: str = "",
        video_filename: str = "",
        frame_width: int = 640,
        frame_height: int = 480,
    ) -> str | None:
        """Write annotations and trails to a .kva file and return the path.

        Returns ``None`` if there is nothing to export.
        """
        has_annotations = bool(annotations)
        has_trails = trail_store is not None and trail_store.point_count > 0
        if not has_annotations and not has_trails:
            return None

        os.makedirs(self._data_dir, exist_ok=True)
        filename = f"swing_{timestamp_tag}{camera_suffix}.kva"
        path = os.path.join(self._data_dir, filename)

        root = ET.Element("KinoveaVideoAnalysis")
        ET.SubElement(root, "FormatVersion").text = _KVA_FORMAT_VERSION
        ET.SubElement(root, "Producer").text = _PRODUCER
        if video_filename:
            ET.SubElement(root, "OriginalFilename").text = video_filename

        # Annotations → Keyframe drawings (all on frame 0 for static overlays)
        if has_annotations:
            keyframes_el = ET.SubElement(root, "Keyframes")
            kf = ET.SubElement(keyframes_el, "Keyframe")
            ET.SubElement(kf, "Position").text = "0"
            drawings_el = ET.SubElement(kf, "Drawings")
            for ann in annotations:
                self._write_annotation(drawings_el, ann, frame_width, frame_height)

        # Club-head trails → Tracks
        if has_trails:
            tracks_el = ET.SubElement(root, "Tracks")
            assert trail_store is not None
            self._write_trail(tracks_el, "left_club_head",
                              trail_store.left_trail, frame_width, frame_height)
            self._write_trail(tracks_el, "right_club_head",
                              trail_store.right_trail, frame_width, frame_height)

        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(path, encoding="utf-8", xml_declaration=True)
        return path

    def _write_annotation(
        self, parent: ET.Element, ann: Annotation,
        width: int, height: int,
    ) -> None:
        """Serialize a single annotation to a KVA Drawing element."""
        from ..camera.annotations import DrawTool

        if ann.tool == DrawTool.LINE and len(ann.points) >= 2:
            el = ET.SubElement(parent, "Drawing", Type="DrawingLine")
            sx, sy = _norm_to_pixel(ann.points[0], width, height)
            ex, ey = _norm_to_pixel(ann.points[1], width, height)
            ET.SubElement(el, "Start").text = f"{sx};{sy}"
            ET.SubElement(el, "End").text = f"{ex};{ey}"
            ET.SubElement(el, "Color").text = _color_hex_to_argb(ann.color)
            ET.SubElement(el, "Width").text = str(int(ann.width))

        elif ann.tool == DrawTool.CIRCLE and len(ann.points) >= 2:
            el = ET.SubElement(parent, "Drawing", Type="DrawingCircle")
            cx, cy = _norm_to_pixel(ann.points[0], width, height)
            ex, ey = _norm_to_pixel(ann.points[1], width, height)
            radius = int(((ex - cx) ** 2 + (ey - cy) ** 2) ** 0.5 + 0.5)
            ET.SubElement(el, "Center").text = f"{cx};{cy}"
            ET.SubElement(el, "Radius").text = str(radius)
            ET.SubElement(el, "Color").text = _color_hex_to_argb(ann.color)
            ET.SubElement(el, "Width").text = str(int(ann.width))

        elif ann.tool == DrawTool.FREEHAND and len(ann.points) >= 2:
            el = ET.SubElement(parent, "Drawing", Type="DrawingPolyline")
            points_str = " ".join(
                f"{px};{py}" for px, py in
                (_norm_to_pixel(p, width, height) for p in ann.points)
            )
            ET.SubElement(el, "Points").text = points_str
            ET.SubElement(el, "Color").text = _color_hex_to_argb(ann.color)
            ET.SubElement(el, "Width").text = str(int(ann.width))

    def _write_trail(
        self, parent: ET.Element, label: str,
        points: list[NormPoint], width: int, height: int,
    ) -> None:
        """Serialize club-head trail points as a KVA Track element."""
        if not points:
            return
        track_el = ET.SubElement(parent, "Track")
        ET.SubElement(track_el, "Label").text = label
        positions = ET.SubElement(track_el, "TrackPositionList")
        for i, pt in enumerate(points):
            px, py = _norm_to_pixel(pt, width, height)
            ET.SubElement(positions, "TrackPosition", T=str(i), X=str(px), Y=str(py))
