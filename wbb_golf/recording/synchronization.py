"""Clock anchors and time references saved with force-plate recordings."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import time


@dataclass(frozen=True)
class ClockAnchor:
    """A paired UTC and local monotonic reading.

    The read uncertainty covers sampling the two clocks, not the accuracy of
    the host UTC clock or latency of an external impact detector.
    """

    utc: str
    monotonic_s: float
    read_uncertainty_s: float

    @classmethod
    def capture(cls) -> "ClockAnchor":
        before = time.monotonic()
        utc = datetime.now(timezone.utc)
        after = time.monotonic()
        return cls(utc.isoformat(), (before + after) / 2, (after - before) / 2)

    def utc_at(self, timestamp: float) -> str:
        origin = datetime.fromisoformat(self.utc)
        return (origin + timedelta(seconds=timestamp - self.monotonic_s)).isoformat()


@dataclass
class RecordingSyncMetadata:
    """Time references for one capture; invalid samples keep their time slots."""

    recording_id: str
    capture_mode: str
    clock_anchor: ClockAnchor
    schema_version: int = 1
    stop_monotonic_s: float | None = None
    first_sample_monotonic_s: float | None = None
    last_sample_monotonic_s: float | None = None
    sample_count: int = 0
    valid_sample_count: int = 0
    events: list[dict] = field(default_factory=list)
    videos: dict[str, dict] = field(default_factory=dict)
    capture_context: dict = field(default_factory=dict)
    companion_errors: list[str] = field(default_factory=list)

    def add_sample(self, timestamp: float, valid: bool) -> None:
        if self.first_sample_monotonic_s is None:
            self.first_sample_monotonic_s = timestamp
        self.last_sample_monotonic_s = timestamp
        self.sample_count += 1
        self.valid_sample_count += int(valid)

    def add_event(self, kind: str, source: str, timestamp: float,
                  external_id: str | None = None) -> None:
        if not math.isfinite(timestamp):
            raise ValueError("Event timestamp must be finite")
        event = {
            "kind": kind,
            "source": source,
            "monotonic_s": timestamp,
            "utc": self.clock_anchor.utc_at(timestamp),
        }
        if external_id is not None:
            event["external_id"] = external_id
        self.events.append(event)

    def register_video(self, camera_id: str, path: str) -> None:
        self.videos[camera_id] = {
            "file": Path(path).name,
            "frame_timestamps_monotonic_s": [],
        }

    def add_video_frame(self, camera_id: str, timestamp: float) -> None:
        self.videos[camera_id]["frame_timestamps_monotonic_s"].append(timestamp)

    def save(self, recording_path: str) -> None:
        data = asdict(self)
        # First sample can predate the start anchor when pre-roll is used.
        for field_name in ("first_sample", "last_sample", "stop"):
            timestamp = data[f"{field_name}_monotonic_s"]
            data[f"{field_name}_utc"] = (
                self.clock_anchor.utc_at(timestamp) if timestamp is not None else None
            )
        path = sync_metadata_path(recording_path)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        temporary.replace(path)


def sync_metadata_path(recording_path: str | Path) -> Path:
    path = Path(recording_path)
    return path.with_name(path.stem + "_metadata.json")


def load_sync_metadata(recording_path: str | Path) -> dict | None:
    """Return the versioned sidecar, or None for legacy recordings."""
    path = sync_metadata_path(recording_path)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError(f"Unsupported synchronization metadata: {path.name}")
    return data
