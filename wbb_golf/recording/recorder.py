"""CSV writer for recording CoP and sensor data."""

import csv
import os
import sys
import time

from ..processing.cop import CoPSample, InvalidCoPSample
from ..processing.compression import CompressionResult
from ..processing.torque import TorqueSample
from .synchronization import ClockAnchor, RecordingSyncMetadata


def get_data_dir() -> str:
    """Return the directory used for swing recordings.

    When running as a PyInstaller frozen app on Windows, data is stored in
    ``%LOCALAPPDATA%/WBBGolf/data/`` so it persists across updates.
    In development mode, a project-relative ``data/`` folder is used.
    """
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        base = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                            "ShanktaurySwingLab")
    else:
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "data")


PROVENANCE_FIELDS = ("left_cells_kg", "right_cells_kg", "source_counts",
                     "left_counts", "right_counts", "pre_tare_cells_kg")
PROVENANCE_COLUMNS = [f"{field}_{corner}" for field in PROVENANCE_FIELDS
                      for corner in ("tl", "tr", "bl", "br")]


def _provenance_values(reading):
    return [value for field in PROVENANCE_FIELDS
            for value in (getattr(reading, field) or ("", "", "", ""))]


COLUMNS = [
    "timestamp", "cop_x", "cop_y", "total_kg",
    "pct_left", "pct_right", "pct_front", "pct_back",
    "raw_tl", "raw_tr", "raw_bl", "raw_br",
    "left_kg", "right_kg",
    "left_pct_front", "left_pct_back",
    "right_pct_front", "right_pct_back",
    "compression_ratio", "compression_angle_deg",
    "torque_nm",
    "cop_valid", "invalid_reason",
    "left_timestamp", "right_timestamp", "device_timestamp_us",
] + PROVENANCE_COLUMNS


class SwingRecorder:
    """Records CoPSample data to CSV files in the data/ directory."""

    def __init__(self, data_dir: str | None = None) -> None:
        self._data_dir = data_dir or get_data_dir()
        self._file = None
        self._writer = None
        self._path: str | None = None
        self._timestamp_tag: str | None = None
        self._sync: RecordingSyncMetadata | None = None

    @property
    def timestamp_tag(self) -> str | None:
        """Return the timestamp tag used for the current recording filename."""
        return self._timestamp_tag

    def start(self, capture_mode: str = "manual") -> str:
        """Open a new CSV file and return its path."""
        if self._file is not None:
            raise RuntimeError("Recording already active")
        os.makedirs(self._data_dir, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        # Use exclusive creation so two captures in one second cannot
        # overwrite each other's CSV or companion files.
        suffix = 0
        while True:
            tag = ts if suffix == 0 else f"{ts}_{suffix:02d}"
            path = os.path.join(self._data_dir, f"swing_{tag}.csv")
            try:
                self._file = open(path, "x", newline="")
                break
            except FileExistsError:
                suffix += 1
        self._timestamp_tag = tag
        self._path = path
        try:
            self._writer = csv.writer(self._file)
            self._writer.writerow(COLUMNS)
            self._sync = RecordingSyncMetadata(tag, capture_mode, ClockAnchor.capture())
            self._sync.save(path)
        except Exception:
            self._file.close()
            self._file = self._writer = None
            raise
        return path

    def write(self, sample: CoPSample | InvalidCoPSample,
              compression: CompressionResult | None = None,
              torque: TorqueSample | None = None,
              impact_detected: bool = False) -> None:
        if self._writer is None:
            return
        valid = not isinstance(sample, InvalidCoPSample)
        if self._sync is not None:
            self._sync.add_sample(sample.timestamp, valid)
            if valid and impact_detected:
                self.add_event("impact", "pressure_phase_estimate", sample.timestamp)
        if isinstance(sample, InvalidCoPSample):
            # Retain acquired sensor values at full precision. Derived force,
            # position, percentages and swing metrics are undefined here.
            row = dict.fromkeys(COLUMNS, "")
            row.update(
                timestamp=f"{sample.timestamp:.4f}",
                raw_tl=sample.raw.top_left,
                raw_tr=sample.raw.top_right,
                raw_bl=sample.raw.bottom_left,
                raw_br=sample.raw.bottom_right,
                cop_valid=0,
                invalid_reason=sample.reason,
                left_timestamp=sample.raw.left_timestamp,
                right_timestamp=sample.raw.right_timestamp,
                device_timestamp_us=sample.raw.device_timestamp_us,
            )
            row.update(zip(PROVENANCE_COLUMNS, _provenance_values(sample.raw)))
            self._writer.writerow([row[column] for column in COLUMNS])
            return
        self._writer.writerow([
            f"{sample.timestamp:.4f}",
            f"{sample.cop_x:.2f}",
            f"{sample.cop_y:.2f}",
            f"{sample.total_kg:.2f}",
            f"{sample.pct_left:.1f}",
            f"{sample.pct_right:.1f}",
            f"{sample.pct_front:.1f}",
            f"{sample.pct_back:.1f}",
            sample.raw.top_left, sample.raw.top_right,
            sample.raw.bottom_left, sample.raw.bottom_right,
            f"{sample.left_kg:.2f}",
            f"{sample.right_kg:.2f}",
            f"{sample.left_pct_front:.1f}",
            f"{sample.left_pct_back:.1f}",
            f"{sample.right_pct_front:.1f}",
            f"{sample.right_pct_back:.1f}",
            f"{compression.peak_force_ratio:.3f}" if compression else "",
            f"{compression.angle_deg:.1f}" if compression else "",
            f"{torque.torque_nm:.3f}" if torque else "",
            1, "",
            sample.raw.left_timestamp, sample.raw.right_timestamp, sample.raw.device_timestamp_us,
        ] + _provenance_values(sample.raw))

    def add_event(self, kind: str, source: str, timestamp: float,
                  external_id: str | None = None) -> None:
        if self._writer is not None and self._sync is not None:
            self._sync.add_event(kind, source, timestamp, external_id)

    def set_capture_context(self, **context) -> None:
        if self._sync is not None:
            self._sync.capture_context.update(context)

    def note_companion_error(self, message: str) -> None:
        if self._sync is not None:
            self._sync.companion_errors.append(message)

    def register_video(self, camera_id: str, path: str) -> None:
        if self._sync is not None:
            self._sync.register_video(camera_id, path)

    def add_video_frame(self, camera_id: str, timestamp: float) -> None:
        if self._sync is not None:
            self._sync.add_video_frame(camera_id, timestamp)

    def stop(self) -> str | None:
        """Close the file and return its path."""
        if self._file:
            self._file.close()
            self._file = None
            self._writer = None
            if self._sync is not None:
                self._sync.stop_monotonic_s = time.monotonic()
                self._sync.save(self._path)
        return self._path
