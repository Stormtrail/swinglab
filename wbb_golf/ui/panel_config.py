"""Persist dashboard dock layout to ~/.config/shanktuary/dashboard_layout.dat."""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QByteArray

CONFIG_DIR = Path.home() / ".config" / "shanktuary"
CONFIG_FILE = CONFIG_DIR / "dashboard_layout.dat"

# Bump this when the dock widget set changes to invalidate old layouts.
LAYOUT_VERSION = 4


def save_dashboard_layout(state: QByteArray) -> None:
    """Write version prefix + raw QByteArray bytes to disk."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    raw = bytes(state)
    CONFIG_FILE.write_bytes(struct.pack("<I", LAYOUT_VERSION) + raw)


def load_dashboard_layout() -> QByteArray | None:
    """Load saved layout.  Returns None on missing file or version mismatch."""
    try:
        data = CONFIG_FILE.read_bytes()
    except OSError:
        return None
    if len(data) < 4:
        return None
    version = struct.unpack("<I", data[:4])[0]
    if version != LAYOUT_VERSION:
        return None
    return QByteArray(data[4:])


def delete_dashboard_layout() -> None:
    """Remove the saved layout file (if it exists)."""
    try:
        CONFIG_FILE.unlink()
    except OSError:
        pass


VISUAL_CONFIG_FILE = CONFIG_DIR / "visual_choices.json"

def load_visual_choices() -> dict[str, str]:
    import json
    try:
        value = json.loads(VISUAL_CONFIG_FILE.read_text(encoding="utf-8"))
        return {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def save_visual_choices(choices: dict[str, str]) -> None:
    import json
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    VISUAL_CONFIG_FILE.write_text(json.dumps(choices, indent=2), encoding="utf-8")
