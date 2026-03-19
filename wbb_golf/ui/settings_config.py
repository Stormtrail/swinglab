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
