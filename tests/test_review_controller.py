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
