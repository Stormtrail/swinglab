"""CSV writer for recording CoP and sensor data."""

import csv
import os
import sys
import time

from ..processing.cop import CoPSample, InvalidCoPSample
from ..processing.compression import CompressionResult
from ..processing.torque import TorqueSample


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
]


class SwingRecorder:
    """Records CoPSample data to CSV files in the data/ directory."""

    def __init__(self, data_dir: str | None = None) -> None:
        self._data_dir = data_dir or get_data_dir()
        self._file = None
        self._writer = None
        self._path: str | None = None
        self._timestamp_tag: str | None = None

    @property
    def timestamp_tag(self) -> str | None:
        """Return the timestamp tag used for the current recording filename."""
        return self._timestamp_tag

    def start(self) -> str:
        """Open a new CSV file and return its path."""
        os.makedirs(self._data_dir, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        self._timestamp_tag = ts
        self._path = os.path.join(self._data_dir, f"swing_{ts}.csv")
        self._file = open(self._path, "w", newline="")
        self._writer = csv.writer(self._file)
        self._writer.writerow(COLUMNS)
        return self._path

    def write(self, sample: CoPSample | InvalidCoPSample,
              compression: CompressionResult | None = None,
              torque: TorqueSample | None = None) -> None:
        if self._writer is None:
            return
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
            )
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
            f"{sample.raw.top_left:.0f}",
            f"{sample.raw.top_right:.0f}",
            f"{sample.raw.bottom_left:.0f}",
            f"{sample.raw.bottom_right:.0f}",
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
        ])

    def stop(self) -> str | None:
        """Close the file and return its path."""
        if self._file:
            self._file.close()
            self._file = None
            self._writer = None
        return self._path
