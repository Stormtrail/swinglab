"""CSV reader for playback of recorded sessions."""

import csv
from .recorder import PROVENANCE_FIELDS

from ..board.base import SensorReading
from ..processing.cop import CoPSample, InvalidCoPSample


def load_recording(path: str) -> list[CoPSample | InvalidCoPSample]:
    """Load a recorded CSV file and return a list of CoPSamples.

    Preserves invalid readings and handles older CSVs without validity or per-foot columns.
    """
    samples = []
    with open(path, "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            tl = float(row["raw_tl"])
            tr = float(row["raw_tr"])
            bl = float(row["raw_bl"])
            br = float(row["raw_br"])
            provenance = {}
            for field in PROVENANCE_FIELDS:
                values = [row.get(f"{field}_{corner}") for corner in ("tl", "tr", "bl", "br")]
                if all(v not in (None, "") for v in values):
                    convert = int if field.endswith("counts") else float
                    provenance[field] = tuple(convert(v) for v in values)
            raw = SensorReading(
                top_left=tl, top_right=tr,
                bottom_left=bl, bottom_right=br,
                timestamp=float(row["timestamp"]),
                left_timestamp=float(row["left_timestamp"]) if row.get("left_timestamp") else None,
                right_timestamp=float(row["right_timestamp"]) if row.get("right_timestamp") else None,
                device_timestamp_us=int(row["device_timestamp_us"]) if row.get("device_timestamp_us") else None,
                **provenance,
            )

            if row.get("cop_valid") == "0":
                samples.append(InvalidCoPSample(raw, row.get("invalid_reason") or "cop_unavailable"))
                continue

            # Per-foot fields: read from CSV or recompute for old files
            if "left_kg" in row:
                left_kg = float(row["left_kg"])
                right_kg = float(row["right_kg"])
                left_pct_front = float(row["left_pct_front"])
                left_pct_back = float(row["left_pct_back"])
                right_pct_front = float(row["right_pct_front"])
                right_pct_back = float(row["right_pct_back"])
            else:
                left = tl + bl
                right = tr + br
                left_kg = left
                right_kg = right
                if left > 0:
                    left_pct_front = 100.0 * tl / left
                    left_pct_back = 100.0 * bl / left
                else:
                    left_pct_front = 0.0
                    left_pct_back = 0.0
                if right > 0:
                    right_pct_front = 100.0 * tr / right
                    right_pct_back = 100.0 * br / right
                else:
                    right_pct_front = 0.0
                    right_pct_back = 0.0

            sample = CoPSample(
                cop_x=float(row["cop_x"]),
                cop_y=float(row["cop_y"]),
                total_kg=float(row["total_kg"]),
                pct_left=float(row["pct_left"]),
                pct_right=float(row["pct_right"]),
                pct_front=float(row["pct_front"]),
                pct_back=float(row["pct_back"]),
                timestamp=float(row["timestamp"]),
                raw=raw,
                left_kg=left_kg,
                right_kg=right_kg,
                left_pct_front=left_pct_front,
                left_pct_back=left_pct_back,
                right_pct_front=right_pct_front,
                right_pct_back=right_pct_back,
            )
            samples.append(sample)
    return samples
