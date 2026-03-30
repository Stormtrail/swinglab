"""Tests for KVA (Kinovea Video Analysis) XML export writer."""

import os
import xml.etree.ElementTree as ET

import pytest

from wbb_golf.camera.annotations import (
    Annotation, AnnotationStore, ClubHeadTrailStore, DrawTool,
)
from wbb_golf.export.kva_writer import KVAWriter, _norm_to_pixel, _color_hex_to_argb


class TestHelpers:
    def test_norm_to_pixel(self):
        assert _norm_to_pixel((0.5, 0.5), 640, 480) == (320, 240)

    def test_norm_to_pixel_origin(self):
        assert _norm_to_pixel((0.0, 0.0), 640, 480) == (0, 0)

    def test_norm_to_pixel_full(self):
        assert _norm_to_pixel((1.0, 1.0), 640, 480) == (640, 480)

    def test_color_hex_to_argb(self):
        assert _color_hex_to_argb("#ff0000") == "FFFF0000"
        assert _color_hex_to_argb("#00ff00") == "FF00FF00"
        assert _color_hex_to_argb("aabbcc") == "FFAABBCC"


class TestKVAWriter:
    def test_returns_none_when_empty(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        assert writer.write([], None, "ts") is None

    def test_writes_line_annotation(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        ann = Annotation(DrawTool.LINE, "#ff0000", 2.0, [(0.1, 0.2), (0.9, 0.8)])
        path = writer.write([ann], None, "test_tag")
        assert path is not None
        assert path.endswith(".kva")

        tree = ET.parse(path)
        root = tree.getroot()
        assert root.tag == "KinoveaVideoAnalysis"
        assert root.find("FormatVersion").text == "2.0"
        assert root.find("Producer").text == "SwingLab"

        drawings = root.findall(".//Drawing")
        assert len(drawings) == 1
        assert drawings[0].get("Type") == "DrawingLine"

    def test_writes_circle_annotation(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        ann = Annotation(DrawTool.CIRCLE, "#00ff00", 3.0, [(0.5, 0.5), (0.6, 0.5)])
        path = writer.write([ann], None, "test")
        tree = ET.parse(path)
        drawing = tree.find(".//Drawing[@Type='DrawingCircle']")
        assert drawing is not None
        assert drawing.find("Radius") is not None

    def test_writes_freehand_annotation(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        pts = [(0.1, 0.1), (0.2, 0.2), (0.3, 0.3), (0.4, 0.4)]
        ann = Annotation(DrawTool.FREEHAND, "#0000ff", 1.0, pts)
        path = writer.write([ann], None, "test")
        tree = ET.parse(path)
        drawing = tree.find(".//Drawing[@Type='DrawingPolyline']")
        assert drawing is not None
        points_text = drawing.find("Points").text
        assert len(points_text.split(" ")) == 4

    def test_writes_trails(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        trail = ClubHeadTrailStore()
        # Manually add points to the trail
        trail._left.extend([(0.1, 0.2), (0.3, 0.4)])
        trail._right.extend([(0.5, 0.6)])

        path = writer.write([], trail, "test")
        assert path is not None
        tree = ET.parse(path)
        tracks = tree.findall(".//Track")
        assert len(tracks) == 2
        labels = [t.find("Label").text for t in tracks]
        assert "left_club_head" in labels
        assert "right_club_head" in labels

    def test_camera_suffix(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        ann = Annotation(DrawTool.LINE, "#ff0000", 2.0, [(0.0, 0.0), (1.0, 1.0)])
        path = writer.write([ann], None, "ts", camera_suffix="_cam_1")
        assert "_cam_1.kva" in path

    def test_video_filename_in_output(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        ann = Annotation(DrawTool.LINE, "#ff0000", 2.0, [(0.0, 0.0), (1.0, 1.0)])
        path = writer.write([ann], None, "ts", video_filename="swing.mp4")
        tree = ET.parse(path)
        assert tree.find("OriginalFilename").text == "swing.mp4"

    def test_creates_data_dir(self, tmp_path):
        out = str(tmp_path / "nested" / "dir")
        writer = KVAWriter(out)
        ann = Annotation(DrawTool.LINE, "#ff0000", 2.0, [(0.0, 0.0), (1.0, 1.0)])
        path = writer.write([ann], None, "ts")
        assert path is not None
        assert os.path.isdir(out)

    def test_empty_trail_store_returns_none(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        trail = ClubHeadTrailStore()  # empty
        assert writer.write([], trail, "ts") is None

    def test_xml_is_valid(self, tmp_path):
        writer = KVAWriter(str(tmp_path))
        ann = Annotation(DrawTool.LINE, "#ff0000", 2.0, [(0.1, 0.2), (0.9, 0.8)])
        trail = ClubHeadTrailStore()
        trail._left.extend([(0.5, 0.5)])
        path = writer.write([ann], trail, "test", video_filename="test.mp4",
                            frame_width=1920, frame_height=1080)
        # Should parse without errors
        tree = ET.parse(path)
        root = tree.getroot()
        assert root.find("Keyframes") is not None
        assert root.find("Tracks") is not None
