"""Hardware-independent pairing, provenance and Wii HID calibration tests."""
import struct
from collections import deque
from unittest.mock import Mock

import pytest

from wbb_golf.board.base import SensorReading, TareOffsets, BoardOrientation, remap_for_orientation
from wbb_golf.board.dual_wbb_backend import DualWbbBackend
from wbb_golf.board import hid_backend
from wbb_golf.processing.cop import CoPCalculator, InvalidCoPSample
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.recording.loader import load_recording


def board(*timestamps):
    q = deque(SensorReading(1.125, 2.25, 3.5, 4.75, ts) for ts in timestamps)
    backend = Mock()
    backend.read.side_effect = lambda: q.popleft() if q else None
    return backend, q


def test_dual_pairs_once_and_preserves_timestamps():
    left, _ = board(1.0)
    right, _ = board(1.01)
    backend = DualWbbBackend(left, right)
    result = backend.read()
    assert result.timestamp == 1.01
    assert (result.left_timestamp, result.right_timestamp) == (1.0, 1.01)
    assert result.top_left == 3.375
    assert result.device_timestamp_us is None
    assert all(backend.read() is None for _ in range(10))


def test_dual_rejects_skew_and_waits_for_new_counterpart():
    left, lq = board(1.0)
    right, rq = board(1.2)
    backend = DualWbbBackend(left, right, max_skew_s=0.05)
    assert backend.read() is None
    assert backend.dropped_left == 1
    lq.append(SensorReading(1, 2, 3, 4, 1.19))
    assert backend.read().timestamp == 1.2
    rq.append(SensorReading(1, 2, 3, 4, 1.2))
    assert backend.read() is None
    assert backend.dropped_right == 1
    assert backend.read() is None


def test_dual_drains_multiple_fresh_pairs_in_order():
    left, _ = board(1.0, 1.02, 1.04)
    right, _ = board(1.01, 1.03, 1.05)
    backend = DualWbbBackend(left, right)
    assert [backend.read().timestamp for _ in range(3)] == [1.01, 1.03, 1.05]
    assert backend.read() is None


def test_provenance_and_precision_survive_tare_orientation_and_csv(tmp_path):
    raw = SensorReading(11.125, 12.25, 13.5, 14.75, 1.02, 1.0, 1.02, 1234)
    transformed = TareOffsets(1, 1, 1, 1).apply(
        remap_for_orientation(raw, BoardOrientation.PORTRAIT))
    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start()
    recorder.write(CoPCalculator().compute(transformed))
    recorder.write(InvalidCoPSample(raw, "tare"))
    recorder.stop()
    parsed = load_recording(path)
    assert parsed[0].raw == transformed
    assert parsed[1].raw == raw


def test_hid_rejects_absent_factory_calibration(monkeypatch):
    device = Mock()
    monkeypatch.setattr(hid_backend.hid, "device", lambda: device)
    monkeypatch.setattr(hid_backend.time, "sleep", lambda _: None)
    backend = hid_backend.HidBackend()
    monkeypatch.setattr(backend, "_read_register", lambda *args: None)
    monkeypatch.setattr(backend, "_write_register", lambda *args: None)
    with pytest.raises(RuntimeError, match="calibration unavailable"):
        backend.open()
    assert not backend.is_open
    device.close.assert_called_once()


def test_hid_rejects_nonmonotonic_calibration():
    bad = struct.pack(">12H", *([1000]*4 + [1000]*4 + [3000]*4))
    with pytest.raises(ValueError, match="Invalid"):
        hid_backend.HidBackend._parse_calibration(bad)


def test_hid_sensor_bytes_are_only_sensor_values():
    backend = hid_backend.HidBackend()
    backend._calibration = backend._parse_calibration(
        struct.pack(">12H", *([1000]*4 + [2000]*4 + [3000]*4)))
    backend._device = Mock()
    backend._device.read.return_value = [0x32, 0, 0] + list(struct.pack(">4H", 2000, 2000, 1000, 2500))
    sample = backend.read()
    assert (sample.top_left, sample.top_right, sample.bottom_left, sample.bottom_right) == (0, 17, 25.5, 17)
    backend._calibration = None
    assert backend.read() is None

def test_dual_native_channels_survive_orientation_tare_and_csv(tmp_path):
    left, lq = board()
    right, rq = board()
    lq.append(SensorReading(1,2,3,4,1.0,source_counts=(101,102,103,104)))
    rq.append(SensorReading(5,6,7,8,1.01,source_counts=(205,206,207,208)))
    backend = DualWbbBackend(left,right)
    backend.orientation = BoardOrientation.PORTRAIT
    raw = backend.read()
    assert raw.left_cells_kg == (1,2,3,4)
    assert raw.right_cells_kg == (5,6,7,8)
    assert raw.left_counts == (101,102,103,104)
    transformed = TareOffsets(.1,.2,.3,.4).apply(raw)
    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start()
    recorder.write(CoPCalculator().compute(transformed))
    recorder.write(InvalidCoPSample(raw, "tare"))
    recorder.stop()
    loaded = load_recording(path)
    assert loaded[0].raw == transformed
    assert loaded[1].raw == raw
    diag = backend.diagnostics()
    assert diag["accepted_pairs"] == 1
    assert diag["mean_pair_skew_s"] == pytest.approx(.01)
    assert diag["left"]["fresh_timestamps"] == 1
    assert diag["right"]["fresh_timestamps"] == 1
