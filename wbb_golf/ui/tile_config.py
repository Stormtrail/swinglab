"""Persist user's tile selection to ~/.config/shanktuary/tile_config.json."""

from __future__ import annotations

import json
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "shanktuary"
CONFIG_FILE = CONFIG_DIR / "tile_config.json"

DEFAULT_TILES: list[str] = [
    "force_bw", "balance_lr", "phase", "cop_speed",
    "torque_nm", "compression",
    "ball_speed", "ball_spin", "club_speed",
]


def load_tile_config() -> list[str]:
    """Load tile key list from JSON, falling back to defaults on any error."""
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list) and all(isinstance(k, str) for k in data):
            return data
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return list(DEFAULT_TILES)


def save_tile_config(keys: list[str]) -> None:
    """Write tile key list to JSON, creating the config dir if needed."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(keys, indent=2), encoding="utf-8")
