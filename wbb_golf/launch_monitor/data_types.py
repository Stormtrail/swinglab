"""Data types for Nova launch monitor shot data."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


def _float_or_none(value: Any) -> float | None:
    """Safely convert a value to float, returning None on failure."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _first_numeric(source: dict[str, Any], *keys: str) -> float | None:
    """Return the first successfully parsed float from *source* for any of *keys*."""
    for key in keys:
        if key in source:
            parsed = _float_or_none(source.get(key))
            if parsed is not None:
                return parsed
    return None


@dataclass
class BallData:
    speed: float | None = None          # mph
    spin_axis: float | None = None      # degrees
    total_spin: float | None = None     # rpm
    back_spin: float | None = None      # rpm
    side_spin: float | None = None      # rpm
    hla: float | None = None            # horizontal launch angle
    vla: float | None = None            # vertical launch angle


@dataclass
class ClubData:
    speed: float | None = None             # mph
    path: float | None = None              # degrees
    face_to_target: float | None = None    # degrees
    angle_of_attack: float | None = None   # degrees
    loft: float | None = None              # degrees
    lie: float | None = None               # degrees
    smash_factor: float | None = None


@dataclass
class NovaShot:
    shot_number: int = 0
    device_id: str = ""
    units: str = "Yards"
    timestamp: float = 0.0                 # time.monotonic() when received
    is_heartbeat: bool = False
    contains_ball_data: bool = False
    contains_club_data: bool = False
    ball: BallData = field(default_factory=BallData)
    club: ClubData = field(default_factory=ClubData)
    raw_json: str = ""                     # original JSON for recording

    @staticmethod
    def from_json_dict(obj: dict[str, Any],
                       timestamp: float | None = None) -> NovaShot:
        """Parse a Nova JSON dict into a NovaShot."""
        import json

        ts = timestamp if timestamp is not None else time.monotonic()

        options = obj.get("ShotDataOptions")
        if not isinstance(options, dict):
            options = {}

        ball_raw = obj.get("BallData")
        if not isinstance(ball_raw, dict):
            ball_raw = {}

        club_raw = obj.get("ClubData")
        if not isinstance(club_raw, dict):
            club_raw = {}

        ball = BallData(
            speed=_first_numeric(ball_raw, "Speed"),
            spin_axis=_first_numeric(ball_raw, "SpinAxis"),
            total_spin=_first_numeric(ball_raw, "TotalSpin"),
            back_spin=_first_numeric(ball_raw, "BackSpin"),
            side_spin=_first_numeric(ball_raw, "SideSpin"),
            hla=_first_numeric(ball_raw, "HLA"),
            vla=_first_numeric(ball_raw, "VLA"),
        )

        club = ClubData(
            speed=_first_numeric(club_raw, "Speed", "SpeedAtImpact"),
            path=_first_numeric(club_raw, "Path"),
            face_to_target=_first_numeric(club_raw, "FaceToTarget"),
            angle_of_attack=_first_numeric(club_raw, "AngleOfAttack"),
            loft=_first_numeric(club_raw, "Loft"),
            lie=_first_numeric(club_raw, "Lie"),
            smash_factor=_first_numeric(club_raw, "SmashFactor"),
        )

        return NovaShot(
            shot_number=int(obj.get("ShotNumber", 0)),
            device_id=str(obj.get("DeviceID", "")),
            units=str(obj.get("Units", "Yards")),
            timestamp=ts,
            is_heartbeat=bool(options.get("IsHeartBeat", False)),
            contains_ball_data=bool(options.get("ContainsBallData", False)),
            contains_club_data=bool(options.get("ContainsClubData", False)),
            ball=ball,
            club=club,
            raw_json=json.dumps(obj),
        )
