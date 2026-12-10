"""Tests for SerialBackend frame parsing and calibration logic."""

import struct
import time

import pytest

from wbb_golf.board.serial_backend import (
    SerialBackend,
    CalibrationData,
    DualPlateReading,
    SYNC,
    FRAME_SIZE,
    PAYLOAD_FMT,
)


def _build_frame(bar_values: list[int], beam_values: list[int],
                 timestamp_us: int = 1000000) -> bytes:
    """Build a valid 47-byte binary frame."""
    buf = bytearray()
    buf += SYNC
    buf += struct.pack("<I", timestamp_us)
    for v in bar_values:
        buf += struct.pack("<i", v)
    for v in beam_values:
        buf += struct.pack("<i", v)
    chk = 0
    for b in buf:
        chk ^= b
    buf += bytes([chk])
    assert len(buf) == FRAME_SIZE
    return bytes(buf)


class FakeSerial:
    """Mock serial.Serial for testing without hardware."""

    def __init__(self, data: bytes = b""):
        self._data = bytearray(data)
        self.is_open = True

    @property
    def in_waiting(self) -> int:
        return len(self._data)

    def read(self, size: int) -> bytes:
        out = bytes(self._data[:size])
        self._data = self._data[size:]
        return out

    def reset_input_buffer(self) -> None:
        self._data.clear()

    def close(self) -> None:
        self.is_open = False

    def inject(self, data: bytes) -> None:
        self._data.extend(data)


def _make_backend(frame_data: bytes,
                  cal: CalibrationData | None = None) -> SerialBackend:
    """Create a SerialBackend with a fake serial port pre-loaded with data."""
    backend = SerialBackend(calibration=cal if cal is not None else CalibrationData.default())
    backend._serial = FakeSerial(frame_data)
    backend._is_open = True
    return backend


class TestFrameParsing:
    def test_valid_frame_produces_reading(self):
        bars = [1000, 2000, 1500, 2500, 3000, 3500, 4000, 4500]
        beams = [50000, 60000]
        frame = _build_frame(bars, beams)

        backend = _make_backend(frame)
        reading = backend.read()

        assert reading is not None
        assert reading.timestamp > 0

    def test_combined_reading_maps_left_right(self):
        # Left foot: TL=100, TR=200, BL=150, BR=250
        # Right foot: TL=300, TR=350, BL=400, BR=450
        bars = [100, 200, 150, 250, 300, 350, 400, 450]
        beams = [0, 0]
        frame = _build_frame(bars, beams)

        # Use identity scale (raw = kg)
        cal = CalibrationData(
            bar_offsets=[0] * 8,
            bar_scales=[1.0] * 8,
            beam_offsets=[0] * 2,
            beam_scales=[1.0] * 2,
        )
        backend = _make_backend(frame, cal)
        reading = backend.read()

        assert reading is not None
        # Combined TL = left front = left TL + left TR = 100 + 200 = 300
        assert reading.top_left == pytest.approx(300.0)
        # Combined BL = left back = left BL + left BR = 150 + 250 = 400
        assert reading.bottom_left == pytest.approx(400.0)
        # Combined TR = right front = right TL + right TR = 300 + 350 = 650
        assert reading.top_right == pytest.approx(650.0)
        # Combined BR = right back = right BL + right BR = 400 + 450 = 850
        assert reading.bottom_right == pytest.approx(850.0)

    def test_dual_reading_preserved(self):
        bars = [10, 20, 30, 40, 50, 60, 70, 80]
        beams = [9999, 8888]
        frame = _build_frame(bars, beams)

        cal = CalibrationData.default()
        backend = _make_backend(frame, cal)
        backend.read()

        dual = backend.last_dual_reading
        assert dual is not None
        assert dual.left_beam_raw == 9999
        assert dual.right_beam_raw == 8888
        assert dual.left.top_left == pytest.approx(10.0)
        assert dual.right.bottom_right == pytest.approx(80.0)

    def test_bad_checksum_skipped(self):
        bars = [100] * 8
        beams = [0, 0]
        frame = bytearray(_build_frame(bars, beams))
        frame[-1] ^= 0xFF  # corrupt checksum

        backend = _make_backend(bytes(frame))
        reading = backend.read()
        assert reading is None

    def test_garbage_before_sync_skipped(self):
        bars = [500] * 8
        beams = [1000, 2000]
        frame = _build_frame(bars, beams)
        data = b"\x00\x01\x02\x03\xFF" + frame  # garbage prefix

        cal = CalibrationData.default()
        backend = _make_backend(data, cal)
        reading = backend.read()

        assert reading is not None
        assert reading.total > 0

    def test_multiple_frames_reads_sequentially(self):
        bars1 = [100] * 8
        bars2 = [200] * 8
        beams = [0, 0]
        data = _build_frame(bars1, beams) + _build_frame(bars2, beams)

        cal = CalibrationData.default()
        backend = _make_backend(data, cal)

        r1 = backend.read()
        assert r1 is not None
        total1 = r1.total

        r2 = backend.read()
        assert r2 is not None
        total2 = r2.total

        assert total2 > total1

    def test_partial_frame_waits(self):
        bars = [100] * 8
        beams = [0, 0]
        frame = _build_frame(bars, beams)

        # Only send half the frame
        backend = _make_backend(frame[:20])
        reading = backend.read()
        assert reading is None

        # Inject the rest
        backend._serial.inject(frame[20:])
        reading = backend.read()
        assert reading is not None


class TestCalibration:
    def test_offset_subtracted(self):
        bars = [1000] * 8
        beams = [5000, 6000]
        frame = _build_frame(bars, beams)

        cal = CalibrationData(
            bar_offsets=[500] * 8,  # tare offset
            bar_scales=[1.0] * 8,
            beam_offsets=[0] * 2,
            beam_scales=[1.0] * 2,
        )
        backend = _make_backend(frame, cal)
        reading = backend.read()

        assert reading is not None
        # Each bar cell: (1000 - 500) * 1.0 = 500
        # Combined TL = left front = 500 + 500 = 1000
        assert reading.top_left == pytest.approx(1000.0)

    def test_scale_applied(self):
        bars = [10000] * 8
        beams = [0, 0]
        frame = _build_frame(bars, beams)

        cal = CalibrationData(
            bar_offsets=[0] * 8,
            bar_scales=[0.001] * 8,  # 10000 counts = 10 kg
            beam_offsets=[0] * 2,
            beam_scales=[1.0] * 2,
        )
        backend = _make_backend(frame, cal)
        reading = backend.read()

        assert reading is not None
        # Each bar cell: 10000 * 0.001 = 10.0 kg
        # Combined TL = 10.0 + 10.0 = 20.0
        assert reading.top_left == pytest.approx(20.0)

    def test_negative_clamped_to_zero(self):
        bars = [100] * 8
        beams = [0, 0]
        frame = _build_frame(bars, beams)

        cal = CalibrationData(
            bar_offsets=[200] * 8,  # offset > raw → negative
            bar_scales=[1.0] * 8,
            beam_offsets=[0] * 2,
            beam_scales=[1.0] * 2,
        )
        backend = _make_backend(frame, cal)
        reading = backend.read()

        assert reading is not None
        assert reading.top_left == 0.0
        assert reading.total == 0.0


def test_uncalibrated_serial_never_emits_kg():
    backend = SerialBackend()
    backend._serial = FakeSerial(_build_frame([100] * 8, [0,0]))
    backend._is_open = True
    assert backend.read() is None
    with pytest.raises(RuntimeError, match="explicit valid calibration"):
        backend.open()
