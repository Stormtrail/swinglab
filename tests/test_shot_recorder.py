"""Tests for the Nova shot recorder."""

import json
import os
import tempfile

import pytest

from wbb_golf.launch_monitor.data_types import NovaShot, BallData, ClubData
from wbb_golf.launch_monitor.shot_recorder import ShotRecorder


@pytest.fixture
def tmp_data_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


def _make_shot(shot_number: int = 1, speed: float = 150.0) -> NovaShot:
    raw = json.dumps({
        "ShotNumber": shot_number,
        "BallData": {"Speed": speed, "TotalSpin": 2800},
        "ShotDataOptions": {"ContainsBallData": True},
    })
    return NovaShot(
        shot_number=shot_number,
        device_id="Test",
        units="Yards",
        timestamp=1000.0 + shot_number,
        is_heartbeat=False,
        contains_ball_data=True,
        contains_club_data=False,
        ball=BallData(speed=speed, total_spin=2800),
        club=ClubData(),
        raw_json=raw,
    )


class TestShotRecorder:
    def test_filename_matches_tag(self, tmp_data_dir):
        rec = ShotRecorder(tmp_data_dir)
        path = rec.start("20260304_120000")
        assert "swing_20260304_120000_shots.json" in path
        rec.stop()

    def test_writes_valid_json(self, tmp_data_dir):
        rec = ShotRecorder(tmp_data_dir)
        rec.start("20260304_120000")
        rec.write(_make_shot(1, 150.0))
        rec.write(_make_shot(2, 155.0))
        path = rec.stop()

        with open(path) as f:
            data = json.load(f)

        assert isinstance(data, list)
        assert len(data) == 2
        assert data[0]["BallData"]["Speed"] == 150.0
        assert data[1]["BallData"]["Speed"] == 155.0
        # Verify timestamp is added
        assert "_timestamp" in data[0]

    def test_stop_without_start_returns_none(self, tmp_data_dir):
        rec = ShotRecorder(tmp_data_dir)
        result = rec.stop()
        assert result is None

    def test_write_without_start_is_noop(self, tmp_data_dir):
        rec = ShotRecorder(tmp_data_dir)
        rec.write(_make_shot())  # Should not raise

    def test_empty_recording(self, tmp_data_dir):
        rec = ShotRecorder(tmp_data_dir)
        rec.start("20260304_130000")
        path = rec.stop()

        with open(path) as f:
            data = json.load(f)
        assert data == []
