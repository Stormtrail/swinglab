"""Tests for the FrameBuffer ring buffer."""

import numpy as np
import pytest

from wbb_golf.camera.frame_buffer import BufferedFrame, FrameBuffer


def _dummy_image(value: int = 0) -> np.ndarray:
    """Return a small 4x4 BGR image filled with *value*."""
    return np.full((4, 4, 3), value, dtype=np.uint8)


class TestBufferedFrame:
    def test_fields(self):
        img = _dummy_image(42)
        bf = BufferedFrame(image=img, timestamp=1.0, frame_index=0,
                           landmarks=None, world_landmarks=None)
        assert bf.timestamp == 1.0
        assert bf.frame_index == 0
        assert bf.landmarks is None
        np.testing.assert_array_equal(bf.image, img)


class TestFrameBuffer:
    def test_default_capacity(self):
        fb = FrameBuffer()
        assert fb.capacity == 900

    def test_custom_capacity(self):
        fb = FrameBuffer(capacity=10)
        assert fb.capacity == 10

    def test_capacity_clamps_to_one(self):
        fb = FrameBuffer(capacity=0)
        assert fb.capacity == 1

    def test_push_requires_recording(self):
        fb = FrameBuffer(capacity=5)
        fb.push(_dummy_image(), 0.0)
        assert fb.frame_count == 0  # not recording, nothing stored

    def test_start_stop_lifecycle(self):
        fb = FrameBuffer(capacity=5)
        fb.start_recording()
        assert fb.is_recording
        for i in range(3):
            fb.push(_dummy_image(i), float(i))
        assert fb.frame_count == 3
        snapshot = fb.stop_recording()
        assert not fb.is_recording
        assert len(snapshot) == 3
        assert snapshot[0].frame_index == 0
        assert snapshot[2].frame_index == 2

    def test_capacity_eviction(self):
        fb = FrameBuffer(capacity=3)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i))
        # Only last 3 should remain
        assert fb.frame_count == 3
        assert fb.get_frame(0) is None  # evicted
        assert fb.get_frame(1) is None  # evicted
        assert fb.get_frame(2) is not None
        assert fb.get_frame(4) is not None

    def test_get_frame_by_index(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i))
        frame = fb.get_frame(3)
        assert frame is not None
        assert frame.frame_index == 3
        assert frame.timestamp == 3.0

    def test_get_frame_out_of_range(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        fb.push(_dummy_image(), 0.0)
        assert fb.get_frame(99) is None
        assert fb.get_frame(-1) is None

    def test_get_frame_empty(self):
        fb = FrameBuffer()
        assert fb.get_frame(0) is None

    def test_image_is_copied(self):
        fb = FrameBuffer(capacity=5)
        fb.start_recording()
        original = _dummy_image(10)
        fb.push(original, 0.0)
        # Mutate the original — buffer should be unaffected
        original[:] = 99
        stored = fb.get_frame(0)
        assert stored is not None
        assert stored.image[0, 0, 0] == 10

    def test_clear(self):
        fb = FrameBuffer(capacity=5)
        fb.start_recording()
        fb.push(_dummy_image(), 0.0)
        fb.clear()
        assert fb.frame_count == 0

    def test_start_recording_clears_old_data(self):
        fb = FrameBuffer(capacity=5)
        fb.start_recording()
        fb.push(_dummy_image(), 0.0)
        fb.stop_recording()
        fb.start_recording()
        assert fb.frame_count == 0

    def test_landmarks_stored(self):
        fb = FrameBuffer(capacity=5)
        fb.start_recording()
        lm = [{"x": 0.5, "y": 0.5}]
        wlm = [{"x": 1.0, "y": 1.0, "z": 0.0}]
        fb.push(_dummy_image(), 0.0, landmarks=lm, world_landmarks=wlm)
        frame = fb.get_frame(0)
        assert frame is not None
        assert frame.landmarks == lm
        assert frame.world_landmarks == wlm

    def test_stop_returns_independent_copy(self):
        fb = FrameBuffer(capacity=5)
        fb.start_recording()
        fb.push(_dummy_image(1), 0.0)
        snapshot = fb.stop_recording()
        # Push more after stopping — snapshot should be unchanged
        fb.start_recording()
        fb.push(_dummy_image(2), 1.0)
        assert len(snapshot) == 1


class TestGetFrameByTimestamp:
    """Tests for timestamp-based frame lookup (SHA-28)."""

    def test_exact_match(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i))
        frame = fb.get_frame_by_timestamp(2.0)
        assert frame is not None
        assert frame.timestamp == 2.0

    def test_nearest_before(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i))
        # 1.3 is closer to 1.0 than 2.0
        frame = fb.get_frame_by_timestamp(1.3)
        assert frame is not None
        assert frame.timestamp == 1.0

    def test_nearest_after(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i))
        # 1.7 is closer to 2.0 than 1.0
        frame = fb.get_frame_by_timestamp(1.7)
        assert frame is not None
        assert frame.timestamp == 2.0

    def test_before_all(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i) + 10.0)
        frame = fb.get_frame_by_timestamp(0.0)
        assert frame is not None
        assert frame.timestamp == 10.0  # first frame

    def test_after_all(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        for i in range(5):
            fb.push(_dummy_image(i), float(i))
        frame = fb.get_frame_by_timestamp(100.0)
        assert frame is not None
        assert frame.timestamp == 4.0  # last frame

    def test_empty_buffer(self):
        fb = FrameBuffer(capacity=10)
        assert fb.get_frame_by_timestamp(1.0) is None

    def test_single_frame(self):
        fb = FrameBuffer(capacity=10)
        fb.start_recording()
        fb.push(_dummy_image(0), 5.0)
        assert fb.get_frame_by_timestamp(5.0).timestamp == 5.0
        assert fb.get_frame_by_timestamp(0.0).timestamp == 5.0
        assert fb.get_frame_by_timestamp(99.0).timestamp == 5.0


def test_lookup_snapshot_is_invalidated_when_ring_evicts_frames():
    fb = FrameBuffer(capacity=2)
    fb.start_recording()
    image = np.zeros((4, 4, 3), dtype=np.uint8)
    fb.push(image, 1.0)
    fb.push(image, 2.0)
    assert fb.get_frame_by_timestamp(1.0).timestamp == 1.0
    fb.push(image, 3.0)
    assert fb.get_frame_by_timestamp(1.0).timestamp == 2.0
    assert fb.get_frame_by_timestamp(4.0).timestamp == 3.0
    fb.clear()
    assert fb.get_frame_by_timestamp(2.0) is None
