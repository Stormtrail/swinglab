"""JSON recorder for Nova launch monitor shot data."""

from __future__ import annotations

import json
import os
from typing import List

from .data_types import NovaShot


class ShotRecorder:
    """Records NovaShot data to JSON files alongside force plate CSV recordings."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir
        self._path: str | None = None
        self._shots: List[dict] = []
        self._active = False

    def start(self, timestamp_tag: str) -> str:
        """Open a new shots JSON file matching the given timestamp tag."""
        os.makedirs(self._data_dir, exist_ok=True)
        self._path = os.path.join(self._data_dir, f"swing_{timestamp_tag}_shots.json")
        self._shots = []
        self._active = True
        self._flush()
        return self._path

    def write(self, shot: NovaShot) -> None:
        """Append a shot and flush to disk."""
        if not self._active:
            return
        try:
            raw = json.loads(shot.raw_json)
        except (json.JSONDecodeError, TypeError):
            raw = {"raw": shot.raw_json}
        raw["_timestamp"] = shot.timestamp
        self._shots.append(raw)
        self._flush()

    def stop(self) -> str | None:
        """Final flush and return the file path (or None if never started)."""
        if not self._active:
            return None
        self._flush()
        self._active = False
        return self._path

    def _flush(self) -> None:
        if self._path is None:
            return
        with open(self._path, "w") as f:
            json.dump(self._shots, f, indent=2)
