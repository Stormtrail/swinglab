"""Tests for ReviewController (non-GUI logic, no QApplication needed for data ops)."""

import numpy as np
import pytest

from wbb_golf.camera.frame_buffer import BufferedFrame
from wbb_golf.ui.review_controller import ReviewController, ReviewFrame


def _make_buffers(n_frames: int = 10, n_cams: int = 1) -> dict[str, list[BufferedFrame]]:
    """Create fake buffer data for *n_cams* cameras, each with *n_frames*."""
    buffers = {}
    for c in range(n_cams):
        cam_id = f"cam_{c}"
        frames = []
        for i in range(n_frames):
            frames.append(BufferedFrame(
                image=np.full((4, 4, 3), i, dtype=np.uint8),
                timestamp=i / 30.0,
                frame_index=i,
                landmarks=None,
                world_landmarks=None,
            ))
        buffers[cam_id] = frames
    return buffers


@pytest.fixture()
def qapp():
    """Provide a minimal QApplication for QObject-based tests."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestLoadFromBuffers:
    def test_total_frames(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(10, 2))
        assert ctrl.total_frames == 10

    def test_initial_position(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        assert ctrl.current_frame == 0

    def test_empty_buffers(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers({})
        assert ctrl.total_frames == 0


class TestSeek:
    def test_seek_middle(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(10))
        ctrl.seek(5)
        assert ctrl.current_frame == 5

    def test_seek_clamp_high(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(10))
        ctrl.seek(100)
        assert ctrl.current_frame == 9

    def test_seek_clamp_low(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(10))
        ctrl.seek(-5)
        assert ctrl.current_frame == 0


class TestStep:
    def test_step_forward(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.step_forward()
        assert ctrl.current_frame == 1

    def test_step_forward_at_end(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.seek(4)
        ctrl.step_forward()
        assert ctrl.current_frame == 4  # stays at end

    def test_step_backward(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.seek(3)
        ctrl.step_backward()
        assert ctrl.current_frame == 2

    def test_step_backward_at_start(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.step_backward()
        assert ctrl.current_frame == 0  # stays at start


class TestFrameEmission:
    def test_frame_changed_on_seek(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5, n_cams=2))
        received = []
        ctrl.frame_changed.connect(lambda frames: received.append(frames))
        ctrl.seek(2)
        assert len(received) == 1
        assert len(received[0]) == 2  # two cameras
        assert isinstance(received[0][0], ReviewFrame)

    def test_position_changed_on_step(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        positions = []
        ctrl.position_changed.connect(lambda cur, tot: positions.append((cur, tot)))
        ctrl.step_forward()
        assert positions[-1] == (1, 5)


class TestPlayPause:
    def test_play_sets_playing(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.play()
        assert ctrl.is_playing
        ctrl.pause()
        assert not ctrl.is_playing

    def test_toggle(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.toggle_play_pause()
        assert ctrl.is_playing
        ctrl.toggle_play_pause()
        assert not ctrl.is_playing

    def test_play_on_empty_does_nothing(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers({})
        ctrl.play()
        assert not ctrl.is_playing


class TestRelease:
    def test_release_resets(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.seek(3)
        ctrl.release()
        assert ctrl.total_frames == 0
        assert ctrl.current_frame == 0
        assert not ctrl.is_playing


class TestSpeed:
    def test_set_speed(self, qapp):
        ctrl = ReviewController()
        ctrl.load_from_buffers(_make_buffers(5))
        ctrl.set_speed(2.0)
        ctrl.play()
        assert ctrl.is_playing
        ctrl.pause()

    def test_speed_clamp(self, qapp):
        ctrl = ReviewController()
        ctrl.set_speed(0.0)
        # should not crash, speed clamped to 0.1


def _make_offset_buffers() -> dict[str, list[BufferedFrame]]:
    """Two cameras with different frame rates and a start-time offset.

    cam_0: 10 frames at 30 fps (timestamps 0.000, 0.033, 0.067, ...)
    cam_1:  8 frames at 25 fps starting 0.050 s later
    """
    buffers: dict[str, list[BufferedFrame]] = {}
    cam0 = []
    for i in range(10):
        cam0.append(BufferedFrame(
            image=np.full((4, 4, 3), i, dtype=np.uint8),
            timestamp=i / 30.0,
            frame_index=i,
            landmarks=None,
            world_landmarks=None,
        ))
    buffers["cam_0"] = cam0

    cam1 = []
    for i in range(8):
        cam1.append(BufferedFrame(
            image=np.full((4, 4, 3), 100 + i, dtype=np.uint8),
            timestamp=0.050 + i / 25.0,
            frame_index=i,
            landmarks=None,
            world_landmarks=None,
        ))
    buffers["cam_1"] = cam1
    return buffers


class TestTimestampSync:
    """SHA-28: timestamp-based multi-camera sync during review."""

    def test_primary_camera_is_longest(self, qapp):
        ctrl = ReviewController()
        bufs = _make_offset_buffers()
        ctrl.load_from_buffers(bufs)
        assert ctrl._primary_cam == "cam_0"  # 10 > 8

    def test_secondary_syncs_by_timestamp(self, qapp):
        """Seeking in the primary should emit the temporally nearest secondary frame."""
        ctrl = ReviewController()
        bufs = _make_offset_buffers()
        ctrl.load_from_buffers(bufs)

        received: list[list] = []
        ctrl.frame_changed.connect(lambda frames: received.append(frames))

        # Seek to frame 0 of primary (ts=0.0).
        # cam_1 starts at 0.050 — its frame 0 is the closest.
        ctrl.seek(0)
        assert len(received) == 1
        cam1_frame = [f for f in received[-1] if f.camera_id == "cam_1"]
        assert len(cam1_frame) == 1
        # cam_1 frame 0 image is filled with 100
        assert cam1_frame[0].image[0, 0, 0] == 100

        # Seek to frame 5 of primary (ts ≈ 0.167).
        # cam_1 nearest: (0.167 - 0.050) / 0.040 ≈ 2.9 → frame 3 (ts=0.170)
        ctrl.seek(5)
        cam1_frame = [f for f in received[-1] if f.camera_id == "cam_1"]
        assert len(cam1_frame) == 1
        expected_ts = 0.050 + 3 / 25.0  # frame 3 → 0.170
        assert cam1_frame[0].image[0, 0, 0] == 103

    def test_single_camera_unchanged(self, qapp):
        """With one camera, behaviour should be identical to before."""
        ctrl = ReviewController()
        bufs = _make_buffers(5, n_cams=1)
        ctrl.load_from_buffers(bufs)
        received: list[list] = []
        ctrl.frame_changed.connect(lambda frames: received.append(frames))
        ctrl.seek(3)
        assert len(received) == 1
        assert len(received[0]) == 1
        assert received[0][0].image[0, 0, 0] == 3

    def test_equal_cameras_still_work(self, qapp):
        """Two cameras with identical timestamps and counts (same as before)."""
        ctrl = ReviewController()
        bufs = _make_buffers(10, n_cams=2)
        ctrl.load_from_buffers(bufs)
        received: list[list] = []
        ctrl.frame_changed.connect(lambda frames: received.append(frames))
        ctrl.seek(7)
        assert len(received) == 1
        assert len(received[0]) == 2
        for rf in received[0]:
            assert rf.image[0, 0, 0] == 7


def test_file_review_uses_recorded_timestamps_for_secondary_camera(qapp, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import sys

    primary = Mock()
    secondary = Mock()
    for capture, count in ((primary, 4), (secondary, 3)):
        capture.isOpened.return_value = True
        capture.get.side_effect = lambda prop, count=count: count if prop == 1 else 30.0
        capture.read.return_value = (True, np.zeros((4, 4, 3), dtype=np.uint8))
    fake_cv2 = SimpleNamespace(
        VideoCapture=lambda path: primary if path == "primary.mp4" else secondary,
        CAP_PROP_FRAME_COUNT=1, CAP_PROP_FPS=2, CAP_PROP_POS_FRAMES=3,
    )
    monkeypatch.setitem(sys.modules, "cv2", fake_cv2)
    controller = ReviewController()
    controller.load_from_files(
        {"cam_0": "primary.mp4", "cam_1": "secondary.mp4"},
        frame_timestamps={"cam_0": [10.0, 10.04, 10.09, 10.13],
                          "cam_1": [10.01, 10.10, 10.16]},
    )
    controller.seek(2)
    assert controller.current_timestamp == 10.09
    primary.set.assert_called_with(3, 2)
    # The secondary frame nearest 10.09 is frame 1; it was also the
    # next sequential frame after the initial read, so no seek is needed.
    assert controller._file_next_frame["cam_1"] == 2
    controller.release()


def test_file_review_falls_back_when_frame_count_does_not_match(qapp, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import sys

    capture = Mock()
    capture.isOpened.return_value = True
    capture.get.side_effect = lambda prop: 4 if prop == 1 else 30.0
    capture.read.return_value = (True, np.zeros((4, 4, 3), dtype=np.uint8))
    monkeypatch.setitem(sys.modules, "cv2", SimpleNamespace(
        VideoCapture=lambda path: capture, CAP_PROP_FRAME_COUNT=1,
        CAP_PROP_FPS=2, CAP_PROP_POS_FRAMES=3,
    ))
    controller = ReviewController()
    controller.load_from_files({"cam_0": "video.mp4"}, frame_timestamps={"cam_0": [10.0]})
    assert controller.current_timestamp is None
    controller.seek(3)
    capture.set.assert_called_with(3, 3)
    controller.release()
