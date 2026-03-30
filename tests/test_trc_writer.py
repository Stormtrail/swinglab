"""Tests for TRC (Track Row Column) export writer."""

import os

import numpy as np
import pytest

from wbb_golf.camera.frame_buffer import BufferedFrame
from wbb_golf.export.trc_writer import TRCWriter, LANDMARK_NAMES, NUM_MARKERS, _to_trc_coords


class _FakeLandmark:
    """Minimal stand-in for a MediaPipe world landmark."""

    def __init__(self, x: float, y: float, z: float):
        self.x = x
        self.y = y
        self.z = z
        self.visibility = 1.0


def _make_landmarks(x=0.0, y=0.0, z=0.0):
    """Return 33 identical fake landmarks."""
    return [_FakeLandmark(x, y, z) for _ in range(NUM_MARKERS)]


def _dummy_image():
    return np.zeros((4, 4, 3), dtype=np.uint8)


def _make_frame(idx: int, ts: float, world_landmarks=None):
    return BufferedFrame(
        image=_dummy_image(),
        timestamp=ts,
        frame_index=idx,
        landmarks=None,
        world_landmarks=world_landmarks,
    )


class TestCoordinateTransform:
    def test_identity(self):
        lm = _FakeLandmark(0.0, 0.0, 0.0)
        x, y, z = _to_trc_coords(lm)
        assert float(x) == 0.0
        assert float(y) == 0.0
        assert float(z) == 0.0

    def test_y_flipped(self):
        lm = _FakeLandmark(0.0, 1.0, 0.0)
        x, y, z = _to_trc_coords(lm)
        assert float(y) == -1000.0

    def test_z_flipped(self):
        lm = _FakeLandmark(0.0, 0.0, 1.0)
        x, y, z = _to_trc_coords(lm)
        assert float(z) == -1000.0

    def test_x_positive(self):
        lm = _FakeLandmark(0.5, 0.0, 0.0)
        x, y, z = _to_trc_coords(lm)
        assert float(x) == 500.0

    def test_meters_to_millimeters(self):
        lm = _FakeLandmark(0.001, -0.002, -0.003)
        x, y, z = _to_trc_coords(lm)
        assert abs(float(x) - 1.0) < 0.01
        assert abs(float(y) - 2.0) < 0.01
        assert abs(float(z) - 3.0) < 0.01


class TestTRCWriter:
    def test_returns_none_when_no_world_landmarks(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        frames = [_make_frame(0, 0.0, world_landmarks=None)]
        assert writer.write(frames, "test_tag") is None

    def test_returns_none_for_empty_frames(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        assert writer.write([], "test_tag") is None

    def test_writes_file(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        frames = [
            _make_frame(0, 0.0, _make_landmarks(0.1, -0.2, 0.3)),
            _make_frame(1, 0.033, _make_landmarks(0.15, -0.25, 0.35)),
        ]
        path = writer.write(frames, "20260330_120000")
        assert path is not None
        assert os.path.isfile(path)
        assert path.endswith(".trc")

    def test_file_content_header(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        frames = [_make_frame(0, 0.0, _make_landmarks())]
        path = writer.write(frames, "test", fps=30.0)
        with open(path) as f:
            lines = f.readlines()
        # Line 1: PathFileType
        assert lines[0].startswith("PathFileType\t4\t(X/Y/Z)")
        # Line 2: metric names
        assert "DataRate" in lines[1]
        assert "NumMarkers" in lines[1]
        # Line 3: metric values
        parts = lines[2].strip().split("\t")
        assert parts[3] == "33"  # NumMarkers
        assert parts[4] == "mm"  # Units
        # Line 4: marker names
        assert "nose" in lines[3]
        assert "left_shoulder" in lines[3]

    def test_data_rows_count(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        frames = [
            _make_frame(i, float(i) * 0.033, _make_landmarks())
            for i in range(5)
        ]
        path = writer.write(frames, "test")
        with open(path) as f:
            lines = f.readlines()
        # 6 header lines + 5 data rows
        assert len(lines) == 11

    def test_camera_suffix(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        frames = [_make_frame(0, 0.0, _make_landmarks())]
        path = writer.write(frames, "ts", camera_suffix="_cam_0")
        assert "_cam_0.trc" in path

    def test_skips_frames_without_landmarks(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        frames = [
            _make_frame(0, 0.0, _make_landmarks()),
            _make_frame(1, 0.033, None),  # no landmarks
            _make_frame(2, 0.066, _make_landmarks()),
        ]
        path = writer.write(frames, "test")
        with open(path) as f:
            lines = f.readlines()
        # 6 header + 2 data (frame 1 skipped)
        assert len(lines) == 8

    def test_coordinate_values_in_output(self, tmp_path):
        writer = TRCWriter(str(tmp_path))
        # All landmarks at (0.1, -0.2, 0.3) meters
        frames = [_make_frame(0, 0.0, _make_landmarks(0.1, -0.2, 0.3))]
        path = writer.write(frames, "test")
        with open(path) as f:
            lines = f.readlines()
        data_line = lines[6]  # first data row
        parts = data_line.strip().split("\t")
        # frame=1, time=0.0000, then X1,Y1,Z1 for nose
        assert parts[0] == "1"
        assert parts[1] == "0.0000"
        # x = 0.1 * 1000 = 100.0, y = -(-0.2)*1000 = 200.0, z = -(0.3)*1000 = -300.0
        assert float(parts[2]) == pytest.approx(100.0)
        assert float(parts[3]) == pytest.approx(200.0)
        assert float(parts[4]) == pytest.approx(-300.0)

    def test_creates_data_dir(self, tmp_path):
        out = str(tmp_path / "sub" / "dir")
        writer = TRCWriter(out)
        frames = [_make_frame(0, 0.0, _make_landmarks())]
        path = writer.write(frames, "test")
        assert path is not None
        assert os.path.isdir(out)

    def test_landmark_names_count(self):
        assert NUM_MARKERS == 33
        assert len(LANDMARK_NAMES) == 33
        assert LANDMARK_NAMES[0] == "nose"
        assert LANDMARK_NAMES[11] == "left_shoulder"
        assert LANDMARK_NAMES[32] == "right_foot_index"
