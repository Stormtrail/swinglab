"""Persistent application settings (JSON file in user config dir).

Uses Pydantic v2 for schema validation with a lenient recovery policy:
unknown top-level keys are preserved (for downgrade compatibility and
future-version round-tripping), and individual fields that fail type
validation are silently replaced with their defaults.

Public API is unchanged: ``load_settings()`` and ``save_settings()``
return and accept plain ``dict`` objects. Callsites do not need to
migrate.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger("shanktuary.settings")

CONFIG_DIR = Path.home() / ".config" / "shanktuary"
CONFIG_FILE = CONFIG_DIR / "settings.json"


class CameraSettings(BaseModel):
    """Persisted per-device camera resolution/fps/rotation."""

    model_config = ConfigDict(extra="ignore")

    width: int
    height: int
    fps: float
    rotation: int = 0


class AppSettings(BaseModel):
    """Top-level application settings schema.

    ``extra='allow'`` means unknown top-level keys are preserved through
    load/save cycles, so a user rolling back to an older version does not
    lose newer-version keys.
    """

    model_config = ConfigDict(extra="allow")

    board_orientation: Literal["landscape", "portrait"] = "landscape"
    first_launch_done: bool = False
    show_benchmarks: bool = False
    benchmark_gender: Literal["male", "female"] = "male"
    benchmark_handicap: int = 15
    audio_threshold: float = 0.25
    audio_cooldown: float = 2.0
    auto_replay: bool = False
    overlay_pose_metrics: list[str] = Field(default_factory=lambda: [
        "hip_rotation",
        "shoulder_rotation",
        "x_factor",
        "torso_forward_bend",
    ])

    camera_settings: dict[str, CameraSettings] = Field(default_factory=dict)
    spatial_calibrations: dict[str, dict] = Field(default_factory=dict)


def _validate_lenient(raw: dict) -> AppSettings:
    """Validate ``raw`` into AppSettings, dropping bad fields on failure.

    On ValidationError, iterates the error list, removes each failing
    top-level field, and retries. Logs each dropped field. Falls back
    to an empty model (all defaults) if recovery itself fails.
    """
    try:
        return AppSettings.model_validate(raw)
    except ValidationError as e:
        bad_top_level = set()
        for err in e.errors():
            loc = err.get("loc") or ()
            if loc:
                bad_top_level.add(loc[0])
        cleaned = {k: v for k, v in raw.items() if k not in bad_top_level}
        for k in bad_top_level:
            log.warning("settings: dropping invalid field %r", k)
        try:
            return AppSettings.model_validate(cleaned)
        except ValidationError as e2:
            log.warning("settings: recovery failed (%s), using defaults", e2)
            return AppSettings()


def load_settings() -> dict:
    """Load settings dict, filling missing keys with defaults.

    Unknown keys in the file are preserved. Fields with invalid types
    are silently replaced with their defaults (warning logged).
    """
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return AppSettings().model_dump()
    if not isinstance(raw, dict):
        log.warning("settings: file does not contain a JSON object, using defaults")
        return AppSettings().model_dump()
    return _validate_lenient(raw).model_dump()


def save_settings(settings: dict) -> None:
    """Persist settings to disk.

    Validates through AppSettings on the way out so the written file is
    guaranteed to be loadable. Unknown keys are preserved (extra='allow').
    Invalid typed fields are dropped via the lenient recovery path.
    """
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    validated = _validate_lenient(settings)
    CONFIG_FILE.write_text(
        json.dumps(validated.model_dump(), indent=2), encoding="utf-8"
    )


def get_camera_settings(device_name: str) -> dict | None:
    """Return persisted ``{width, height, fps, rotation}`` for *device_name*, or ``None``."""
    cam_map = load_settings().get("camera_settings", {})
    return cam_map.get(device_name)


def save_camera_settings(device_name: str, width: int, height: int,
                         fps: float, rotation: int = 0) -> None:
    """Persist resolution/fps/rotation for a camera keyed by its device name."""
    settings = load_settings()
    cam_map = settings.setdefault("camera_settings", {})
    cam_map[device_name] = {
        "width": width, "height": height, "fps": fps, "rotation": rotation,
    }
    save_settings(settings)


def get_spatial_calibration(device_name: str) -> dict | None:
    """Return persisted spatial calibration dict for *device_name*, or ``None``."""
    cal_map = load_settings().get("spatial_calibrations", {})
    return cal_map.get(device_name)


def save_spatial_calibration(device_name: str, calibration_dict: dict) -> None:
    """Persist spatial calibration for a camera keyed by its device name."""
    settings = load_settings()
    cal_map = settings.setdefault("spatial_calibrations", {})
    cal_map[device_name] = calibration_dict
    save_settings(settings)
