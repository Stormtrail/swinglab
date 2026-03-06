"""Tests for VideoRecorder lifecycle.

Skipped if opencv-python is not installed.
"""

import os
import tempfile

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="opencv-python required")

from wbb_golf.camera.video_recorder import VideoRecorder


@pytest.fixture
def tmp_data_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


class TestVideoRecorder:
    def test_filename_matches_tag(self, tmp_data_dir):
        rec = VideoRecorder(tmp_data_dir)
        path = rec.start("20260304_120000")
        assert "swing_20260304_120000.mp4" in path
        rec.stop()

    def test_write_and_stop_produces_file(self, tmp_data_dir):
        rec = VideoRecorder(tmp_data_dir, fps=10.0)
        path = rec.start("test_tag")

        # Write a few dummy frames
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        for i in range(5):
            frame[:] = i * 50
            rec.write(frame)

        result_path = rec.stop()
        assert result_path == path
        assert os.path.isfile(result_path)
        assert os.path.getsize(result_path) > 0

    def test_stop_without_start_returns_none(self, tmp_data_dir):
        rec = VideoRecorder(tmp_data_dir)
        assert rec.stop() is None

    def test_stop_without_write_returns_path(self, tmp_data_dir):
        """Start without writing any frames — file may be empty but path returned."""
        rec = VideoRecorder(tmp_data_dir)
        path = rec.start("empty_tag")
        result = rec.stop()
        assert result == path

    def test_video_is_readable(self, tmp_data_dir):
        """Verify the output file can be opened by cv2."""
        rec = VideoRecorder(tmp_data_dir, fps=10.0)
        rec.start("readable_test")

        frame = np.full((240, 320, 3), 128, dtype=np.uint8)
        for _ in range(10):
            rec.write(frame)

        path = rec.stop()
        cap = cv2.VideoCapture(path)
        assert cap.isOpened()
        ok, read_frame = cap.read()
        assert ok
        assert read_frame.shape[:2] == (240, 320)
        cap.release()
