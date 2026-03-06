"""Tests for the CoP pre-roll ring buffer."""

import pytest

from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPSample
from wbb_golf.processing.compression import CompressionResult
from wbb_golf.processing.torque import TorqueSample
from wbb_golf.recording.cop_preroll import CoPBufferedSample, CoPPreRollBuffer


def _make_sample(ts: float = 0.0) -> CoPSample:
    """Create a minimal CoPSample for testing."""
    return CoPSample(
        cop_x=0.0, cop_y=0.0, total_kg=70.0,
        pct_left=50.0, pct_right=50.0,
        pct_front=50.0, pct_back=50.0,
        timestamp=ts,
        raw=SensorReading(
            top_left=100, top_right=100,
            bottom_left=100, bottom_right=100,
            timestamp=ts,
        ),
    )


class TestCoPBufferedSample:
    def test_fields(self):
        s = _make_sample(1.0)
        comp = CompressionResult(peak_force_ratio=1.2, angle_deg=45.0, timestamp=1.0)
        torque = TorqueSample(torque_nm=5.0, timestamp=1.0)
        bs = CoPBufferedSample(sample=s, compression=comp, torque=torque)
        assert bs.sample is s
        assert bs.compression is comp
        assert bs.torque is torque

    def test_defaults_none(self):
        s = _make_sample()
        bs = CoPBufferedSample(sample=s)
        assert bs.compression is None
        assert bs.torque is None


class TestCoPPreRollBuffer:
    def test_default_capacity(self):
        buf = CoPPreRollBuffer()
        assert buf.capacity == 180

    def test_custom_capacity(self):
        buf = CoPPreRollBuffer(capacity=10)
        assert buf.capacity == 10

    def test_capacity_clamps_to_one(self):
        buf = CoPPreRollBuffer(capacity=0)
        assert buf.capacity == 1

    def test_push_and_len(self):
        buf = CoPPreRollBuffer(capacity=10)
        assert len(buf) == 0
        buf.push(_make_sample(0.0))
        buf.push(_make_sample(1.0))
        assert len(buf) == 2

    def test_push_always_accepts(self):
        """Unlike FrameBuffer, no start/stop gating — pushes always work."""
        buf = CoPPreRollBuffer(capacity=5)
        for i in range(3):
            buf.push(_make_sample(float(i)))
        assert len(buf) == 3

    def test_capacity_eviction(self):
        buf = CoPPreRollBuffer(capacity=3)
        for i in range(5):
            buf.push(_make_sample(float(i)))
        assert len(buf) == 3
        items = buf.flush()
        assert items[0].sample.timestamp == 2.0
        assert items[2].sample.timestamp == 4.0

    def test_flush_returns_and_clears(self):
        buf = CoPPreRollBuffer(capacity=10)
        for i in range(5):
            buf.push(_make_sample(float(i)))
        items = buf.flush()
        assert len(items) == 5
        assert len(buf) == 0
        # Timestamps preserved in order
        for i, item in enumerate(items):
            assert item.sample.timestamp == float(i)

    def test_flush_empty(self):
        buf = CoPPreRollBuffer()
        assert buf.flush() == []

    def test_clear(self):
        buf = CoPPreRollBuffer(capacity=10)
        buf.push(_make_sample())
        buf.clear()
        assert len(buf) == 0

    def test_push_with_compression_and_torque(self):
        buf = CoPPreRollBuffer(capacity=5)
        comp = CompressionResult(peak_force_ratio=1.5, angle_deg=30.0, timestamp=1.0)
        torque = TorqueSample(torque_nm=3.0, timestamp=1.0)
        buf.push(_make_sample(1.0), compression=comp, torque=torque)
        items = buf.flush()
        assert len(items) == 1
        assert items[0].compression is comp
        assert items[0].torque is torque
