"""Recording, pre-roll and playback synchronization regressions."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPCalculator, InvalidCoPSample
from wbb_golf.recording.cop_preroll import CoPPreRollBuffer
from wbb_golf.recording.loader import load_recording
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.recording.synchronization import ClockAnchor, load_sync_metadata
from wbb_golf.ui.main_window import MainWindow
from wbb_golf.ui.playback import PlaybackController


def sample(timestamp, load=20):
    return CoPCalculator().compute(SensorReading(load, load, load, load, timestamp))


def test_anchor_and_sidecar_preserve_preroll_and_event_sources(tmp_path, monkeypatch):
    anchor = ClockAnchor("2026-12-09T18:00:00+00:00", 100.0, 0.0001)
    monkeypatch.setattr(ClockAnchor, "capture", lambda: anchor)
    monkeypatch.setattr("wbb_golf.recording.recorder.time.monotonic", lambda: 102.0)
    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start(capture_mode="auto")
    assert load_sync_metadata(path)["stop_monotonic_s"] is None
    recorder.add_event("trigger", "nova_udp_receipt", 100.0)
    recorder.write(sample(98.0), impact_detected=True)
    recorder.write(InvalidCoPSample(SensorReading(0, 0, 0, 0, 99.0), "cop_unavailable"))
    recorder.write(sample(101.0))
    recorder.add_event("launch_monitor_shot", "nova_tcp_receipt", 100.5, "device:4")
    recorder.register_video("cam_0", str(tmp_path / "video.mp4"))
    recorder.add_video_frame("cam_0", 98.1)
    recorder.add_video_frame("cam_0", 98.15)
    recorder.stop()

    meta = load_sync_metadata(path)
    assert meta["schema_version"] == 1
    assert meta["recording_id"] == recorder.timestamp_tag
    assert meta["capture_mode"] == "auto"
    assert meta["clock_anchor"]["utc"] == anchor.utc
    assert meta["clock_anchor"]["monotonic_s"] == 100.0
    assert meta["sample_count"] == 3
    assert meta["valid_sample_count"] == 2
    assert meta["first_sample_utc"] == "2026-12-09T17:59:58+00:00"
    assert meta["last_sample_utc"] == "2026-12-09T18:00:01+00:00"
    assert meta["stop_utc"] == "2026-12-09T18:00:02+00:00"
    assert [event["source"] for event in meta["events"]] == [
        "nova_udp_receipt", "pressure_phase_estimate", "nova_tcp_receipt"
    ]
    assert meta["events"][1]["utc"] == meta["first_sample_utc"]
    assert meta["events"][2]["external_id"] == "device:4"
    assert meta["videos"]["cam_0"] == {
        "file": "video.mp4", "frame_timestamps_monotonic_s": [98.1, 98.15]
    }
    assert [row.timestamp for row in load_recording(path)] == [98, 99, 101]


def test_same_second_captures_are_distinct(tmp_path, monkeypatch):
    monkeypatch.setattr("wbb_golf.recording.recorder.time.strftime", lambda fmt: "20261209_100000")
    recorder = SwingRecorder(str(tmp_path))
    first = recorder.start()
    recorder.write(sample(100))
    recorder.stop()
    second = recorder.start()
    recorder.write(sample(200))
    recorder.stop()
    assert first != second
    assert load_recording(first)[0].timestamp == 100
    assert load_recording(second)[0].timestamp == 200
    assert load_sync_metadata(first)["recording_id"] == "20261209_100000"
    assert load_sync_metadata(second)["recording_id"] == "20261209_100000_01"


def test_reading_legacy_metadata_is_optional(tmp_path):
    assert load_sync_metadata(tmp_path / "old.csv") is None


def test_wall_clock_anchor_uses_utc_and_bounds_sampling_error(monkeypatch):
    times = iter((99.98, 100.02))
    monkeypatch.setattr("wbb_golf.recording.synchronization.time.monotonic", lambda: next(times))
    anchor = ClockAnchor.capture()
    assert anchor.monotonic_s == pytest.approx(100.0)
    assert anchor.read_uncertainty_s == pytest.approx(0.02)
    assert datetime.fromisoformat(anchor.utc).tzinfo == timezone.utc


def test_preroll_preserves_about_three_seconds_at_100_hz():
    buffer = CoPPreRollBuffer(capacity=1000, duration_s=3.0)
    for index in range(501):
        buffer.push(sample(index / 100), impact_detected=index == 250)
    rows = buffer.flush()
    assert rows[0].sample.timestamp == 2.0
    assert rows[-1].sample.timestamp == 5.0
    assert len(rows) == 301
    assert [row.sample.timestamp for row in rows if row.impact_detected] == [2.5]


def test_playback_drains_due_samples_with_relative_timestamps(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("wbb_golf.ui.playback.time.monotonic", lambda: now[0])
    playback = PlaybackController([sample(10.0), sample(10.01), sample(10.02)])
    playback.start()
    now[0] += 0.03
    readings = [playback.read(), playback.read(), playback.read()]
    assert [reading.timestamp for reading in readings] == pytest.approx([100.0, 100.01, 100.02])
    assert playback.finished


def test_review_maps_by_time_and_skips_invalid_force_slots():
    invalid = InvalidCoPSample(SensorReading(0, 0, 0, 0, 10.1), "cop_unavailable")
    readings = [sample(10.0), invalid, sample(11.0)]
    window = SimpleNamespace(_review_force_samples=readings, _review_ctrl=Mock(current_timestamp=10.1))
    assert MainWindow._force_sample_for_frame(window, 0, 10) is None
    window._review_ctrl.current_timestamp = 10.95
    assert MainWindow._force_sample_for_frame(window, 0, 10) == readings[-1]
    window._review_ctrl.current_timestamp = 9.0
    assert MainWindow._force_sample_for_frame(window, 0, 10) is None
    window._review_ctrl = None
    assert MainWindow._force_sample_for_frame(window, 9, 10) == readings[-1]


def test_trigger_during_active_recording_adds_timestamped_event():
    recorder = Mock()
    window = SimpleNamespace(_recorder=recorder)
    MainWindow._on_auto_trigger(window, "audio_threshold", 123.0)
    recorder.add_event.assert_called_once_with("trigger", "audio_threshold", 123.0)
