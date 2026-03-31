"""Persistent application settings (JSON file in user config dir)."""

import json
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "shanktuary"
CONFIG_FILE = CONFIG_DIR / "settings.json"

_DEFAULTS = {
    "board_orientation": "landscape",
    "first_launch_done": False,
    "show_benchmarks": False,
    "benchmark_gender": "male",
    "benchmark_handicap": 15,
    "audio_threshold": 0.25,
    "audio_cooldown": 2.0,
    "auto_replay": False,
}


def load_settings() -> dict:
    """Load settings dict, filling missing keys with defaults."""
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return {**_DEFAULTS, **data}
    except (OSError, json.JSONDecodeError, ValueError):
        return dict(_DEFAULTS)


def save_settings(settings: dict) -> None:
    """Persist settings to disk."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )


def get_camera_settings(device_name: str) -> dict | None:
    """Return persisted ``{width, height, fps}`` for *device_name*, or ``None``."""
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
