"""Read-only inspection of recorded load data and user-owned review annotations."""
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import numpy as np
from ..processing.cop import InvalidCoPSample
from .loader import load_recording
from .synchronization import load_sync_metadata

CHECKPOINTS = ("Address", "Top", "Transition", "Impact", "Finish")


def review_path(path):
    path = Path(path)
    return path.with_name(path.stem + "_review.json")


@dataclass
class RecordingReview:
    path: Path
    samples: list
    checkpoints: dict[str, int] = field(default_factory=dict)
    reference: bool = False

    @classmethod
    def load(cls, path):
        path = Path(path)
        samples = load_recording(str(path))
        if not samples or any(not math.isfinite(s.timestamp) for s in samples):
            raise ValueError("Recording has no usable timestamped samples")
        if any(b.timestamp < a.timestamp for a, b in zip(samples, samples[1:])):
            raise ValueError("Recording timestamps are not sorted")
        obj = cls(path, samples)
        try:
            data = json.loads(review_path(path).read_text(encoding="utf-8"))
            if data.get("schema_version") == 1:
                obj.reference = data.get("reference") is True
                obj.checkpoints = {
                    name: index for name, index in data.get("checkpoints", {}).items()
                    if name in CHECKPOINTS and type(index) is int and 0 <= index < len(samples)
                }
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return obj

    def save(self):
        path = review_path(self.path)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps({
            "schema_version": 1, "reference": self.reference,
            "checkpoints": self.checkpoints,
        }, indent=2), encoding="utf-8")
        temporary.replace(path)

    def set_checkpoint(self, name, index):
        if name not in CHECKPOINTS or not 0 <= index < len(self.samples):
            raise ValueError("Unknown checkpoint or sample index")
        self.checkpoints[name] = index
        self.save()

    def axis(self, alignment="elapsed"):
        t = np.array([s.timestamp for s in self.samples])
        if alignment == "impact":
            if "Impact" not in self.checkpoints:
                raise ValueError("Set a manual Impact checkpoint in each recording")
            return t - t[self.checkpoints["Impact"]]
        if alignment == "phase":
            if any(name not in self.checkpoints for name in CHECKPOINTS):
                raise ValueError("Set all five checkpoints in each recording")
            marks = [t[self.checkpoints[name]] for name in CHECKPOINTS]
            if any(b <= a for a, b in zip(marks, marks[1:])):
                raise ValueError("Phase checkpoints must be in chronological order")
            return np.interp(t, marks, np.arange(5), left=np.nan, right=np.nan)
        return t - t[0]

    def values(self, key):
        allowed = {"pct_left", "pct_right", "pct_front", "pct_back", "total_kg", "cop_x", "cop_y"}
        if key not in allowed:
            raise ValueError("Unknown comparison metric")
        return np.array([float(getattr(s, key)) if not isinstance(s, InvalidCoPSample) else np.nan
                         for s in self.samples])

    def video_at(self, index, camera_id=None):
        """Return a verified timestamped companion frame; never guess legacy timing."""
        try:
            meta = load_sync_metadata(self.path)
            videos = (meta or {}).get("videos", {})
            if not videos:
                return None
            camera_id = camera_id if camera_id in videos else next(iter(videos))
            video = videos[camera_id]
            times = np.array(video["frame_timestamps_monotonic_s"], dtype=float)
            if not len(times) or not np.all(np.isfinite(times)) or np.any(np.diff(times) < 0):
                return None
            target = self.samples[index].timestamp
            if target < times[0] or target > times[-1]:
                return None
            frame = int(np.argmin(abs(times - target)))
            path = self.path.parent / Path(video["file"]).name
            return path, frame, float(times[frame] - target)
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            return None


def consistency_range(reviews, key, alignment, grid):
    """Min/max among selected recordings, restricted to contiguous valid support."""
    rows = []
    for review in reviews:
        x, y = review.axis(alignment), review.values(key)
        row = np.full(len(grid), np.nan)
        valid = np.isfinite(x) & np.isfinite(y)
        # Invalid samples and long intervals must not be bridged by interpolation.
        # Gap comparison uses real timestamps even when the display uses phases.
        times = np.array([s.timestamp for s in review.samples])
        start = 0
        while start < len(x):
            if not valid[start]:
                start += 1
                continue
            end = start + 1
            while end < len(x) and valid[end] and 0 < times[end] - times[end-1] <= .1:
                end += 1
            if end - start >= 2:
                mask = (grid >= x[start]) & (grid <= x[end-1])
                row[mask] = np.interp(grid[mask], x[start:end], y[start:end])
            start = end
        rows.append(row)
    if not rows:
        return np.full(len(grid), np.nan), np.full(len(grid), np.nan)
    rows = np.array(rows)
    # Report only where every selected recording has valid support.
    covered = np.all(np.isfinite(rows), axis=0)
    lo = np.full(len(grid), np.nan)
    hi = lo.copy()
    lo[covered] = rows[:, covered].min(axis=0)
    hi[covered] = rows[:, covered].max(axis=0)
    return lo, hi
