"""Tests for Nova launch monitor data types and JSON parsing."""

import time

import pytest

from wbb_golf.launch_monitor.data_types import (
    BallData,
    ClubData,
    NovaShot,
    _float_or_none,
)


class TestFloatOrNone:
    def test_int(self):
        assert _float_or_none(42) == 42.0

    def test_float(self):
        assert _float_or_none(3.14) == 3.14

    def test_string_valid(self):
        assert _float_or_none("  2.5  ") == 2.5

    def test_string_invalid(self):
        assert _float_or_none("abc") is None

    def test_none(self):
        assert _float_or_none(None) is None

    def test_empty_string(self):
        assert _float_or_none("") is None

    def test_bool(self):
        # bool is subclass of int
        assert _float_or_none(True) == 1.0

    def test_list(self):
        assert _float_or_none([1, 2]) is None


class TestNovaShotFromJsonDict:
    SAMPLE_SHOT = {
        "ShotNumber": 5,
        "DeviceID": "TestNova",
        "Units": "Yards",
        "APIversion": "1",
        "BallData": {
            "Speed": 150.3,
            "SpinAxis": -2.1,
            "TotalSpin": 2800,
            "BackSpin": 2700,
            "SideSpin": -300,
            "HLA": 1.5,
            "VLA": 12.4,
        },
        "ClubData": {
            "Speed": 105.0,
            "Path": -1.2,
            "FaceToTarget": 0.5,
            "AngleOfAttack": -3.0,
            "Loft": 14.5,
            "Lie": 62.0,
            "SmashFactor": 1.43,
        },
        "ShotDataOptions": {
            "ContainsBallData": True,
            "ContainsClubData": True,
            "IsHeartBeat": False,
        },
    }

    def test_parses_ball_data(self):
        shot = NovaShot.from_json_dict(self.SAMPLE_SHOT, timestamp=100.0)
        assert shot.ball.speed == 150.3
        assert shot.ball.total_spin == 2800
        assert shot.ball.hla == 1.5
        assert shot.ball.vla == 12.4
        assert shot.ball.spin_axis == -2.1
        assert shot.ball.back_spin == 2700
        assert shot.ball.side_spin == -300

    def test_parses_club_data(self):
        shot = NovaShot.from_json_dict(self.SAMPLE_SHOT, timestamp=100.0)
        assert shot.club.speed == 105.0
        assert shot.club.path == -1.2
        assert shot.club.face_to_target == 0.5
        assert shot.club.angle_of_attack == -3.0
        assert shot.club.loft == 14.5
        assert shot.club.lie == 62.0
        assert shot.club.smash_factor == 1.43

    def test_parses_metadata(self):
        shot = NovaShot.from_json_dict(self.SAMPLE_SHOT, timestamp=100.0)
        assert shot.shot_number == 5
        assert shot.device_id == "TestNova"
        assert shot.units == "Yards"
        assert shot.timestamp == 100.0
        assert shot.is_heartbeat is False
        assert shot.contains_ball_data is True
        assert shot.contains_club_data is True

    def test_heartbeat_detection(self):
        hb = {
            "ShotNumber": 0,
            "DeviceID": "TestNova",
            "Units": "Yards",
            "ShotDataOptions": {
                "ContainsBallData": False,
                "ContainsClubData": False,
                "IsHeartBeat": True,
            },
        }
        shot = NovaShot.from_json_dict(hb, timestamp=1.0)
        assert shot.is_heartbeat is True
        assert shot.contains_ball_data is False

    def test_missing_fields_are_none(self):
        minimal = {"ShotNumber": 1}
        shot = NovaShot.from_json_dict(minimal, timestamp=1.0)
        assert shot.ball.speed is None
        assert shot.ball.total_spin is None
        assert shot.club.speed is None
        assert shot.club.path is None
        assert shot.is_heartbeat is False

    def test_raw_json_preserved(self):
        import json
        shot = NovaShot.from_json_dict(self.SAMPLE_SHOT, timestamp=1.0)
        restored = json.loads(shot.raw_json)
        assert restored["ShotNumber"] == 5
        assert restored["BallData"]["Speed"] == 150.3

    def test_timestamp_defaults_to_monotonic(self):
        before = time.monotonic()
        shot = NovaShot.from_json_dict({"ShotNumber": 1})
        after = time.monotonic()
        assert before <= shot.timestamp <= after

    def test_string_numeric_values(self):
        obj = {
            "ShotNumber": 1,
            "BallData": {"Speed": "155.5", "TotalSpin": "3000"},
            "ShotDataOptions": {"ContainsBallData": True},
        }
        shot = NovaShot.from_json_dict(obj, timestamp=1.0)
        assert shot.ball.speed == 155.5
        assert shot.ball.total_spin == 3000.0
