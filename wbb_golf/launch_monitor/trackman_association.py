"""Offline, conservative association of imported shots with SwingLab impacts.

Input is an explicitly normalized CSV, not an assumed proprietary Trackman
export schema. Original shot fields are retained for later adapter work.
"""

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path

from ..recording.synchronization import load_sync_metadata


EVENT_SOURCES = ("pressure_phase_estimate", "audio_threshold", "nova_udp_receipt")


def parse_utc(value: str) -> datetime:
    """Require an explicit UTC offset to avoid guessing a launch monitor's zone."""
    if not isinstance(value, str):
        raise ValueError("Timestamp must be an ISO 8601 string with a UTC offset")
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must include a UTC offset")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class ImportedShot:
    shot_id: str
    timestamp: datetime
    fields: dict[str, str]


@dataclass(frozen=True)
class ImpactCandidate:
    recording_file: str
    recording_id: str
    event_index: int
    source: str
    timestamp: datetime
    monotonic_s: float
    offset_from_first_sample_s: float
    video_files: tuple[str, ...]


def load_imported_shots(path: str | Path, id_column: str = "shot_id",
                        timestamp_column: str = "shot_utc") -> list[ImportedShot]:
    shots = []
    seen = set()
    with Path(path).open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not {id_column, timestamp_column} <= set(reader.fieldnames):
            raise ValueError(f"CSV needs columns {id_column!r} and {timestamp_column!r}")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("CSV column names must be unique")
        for line, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CSV row {line}: field count does not match header")
            shot_id = row[id_column].strip()
            if not shot_id or shot_id in seen:
                raise ValueError(f"CSV row {line}: shot ID must be nonempty and unique")
            try:
                timestamp = parse_utc(row[timestamp_column])
            except ValueError as exc:
                raise ValueError(f"CSV row {line}: {exc}") from exc
            shots.append(ImportedShot(shot_id, timestamp, row))
            seen.add(shot_id)
    return shots


def scan_impacts(recordings_dir: str | Path, event_source: str
                 ) -> tuple[list[ImpactCandidate], list[dict]]:
    if event_source not in EVENT_SOURCES:
        raise ValueError(f"Unknown impact event source: {event_source}")
    directory = Path(recordings_dir)
    if not directory.is_dir():
        raise ValueError(f"Recordings directory does not exist: {directory}")
    candidates = []
    skipped = []
    for recording in sorted(directory.glob("swing_*.csv")):
        try:
            metadata = load_sync_metadata(recording)
            if metadata is None:
                skipped.append({"recording_file": recording.name, "reason": "missing_metadata"})
                continue
            if metadata["stop_monotonic_s"] is None:
                skipped.append({"recording_file": recording.name, "reason": "unfinished_recording"})
                continue
            first = metadata["first_sample_monotonic_s"]
            last = metadata["last_sample_monotonic_s"]
            if first is None or last is None:
                skipped.append({"recording_file": recording.name, "reason": "no_samples"})
                continue
            if not math.isfinite(first) or not math.isfinite(last) or first > last:
                raise ValueError("Invalid sample time bounds")
            recording_id = metadata["recording_id"]
            if not isinstance(recording_id, str) or not recording_id:
                raise ValueError("Invalid recording ID")
            videos = tuple(video["file"] for video in metadata.get("videos", {}).values())
            current = []
            for index, event in enumerate(metadata["events"]):
                if event["source"] != event_source:
                    continue
                expected_kind = "impact" if event_source == "pressure_phase_estimate" else "trigger"
                if event["kind"] != expected_kind:
                    continue
                timestamp = event["monotonic_s"]
                if not math.isfinite(timestamp) or not first <= timestamp <= last:
                    continue
                current.append(ImpactCandidate(
                    recording.name, recording_id, index, event_source, parse_utc(event["utc"]),
                    timestamp, timestamp - first, videos,
                ))
            candidates.extend(current)
            if not current:
                skipped.append({"recording_file": recording.name, "reason": "no_matching_events"})
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            skipped.append({"recording_file": recording.name, "reason": "invalid_metadata",
                            "detail": str(exc)})
    return candidates, skipped


def _candidate_record(candidate: ImpactCandidate, corrected: datetime) -> dict:
    return {
        "recording_file": candidate.recording_file,
        "recording_id": candidate.recording_id,
        "event_index": candidate.event_index,
        "event_source": candidate.source,
        "event_utc": candidate.timestamp.isoformat(),
        "event_monotonic_s": candidate.monotonic_s,
        "delta_seconds": (candidate.timestamp - corrected).total_seconds(),
        "offset_from_first_sample_s": candidate.offset_from_first_sample_s,
        "video_files": list(candidate.video_files),
    }


def associate_shots(shots: list[ImportedShot], candidates: list[ImpactCandidate],
                    tolerance_seconds: float = 1.0, clock_offset_seconds: float = 0.0
                    ) -> list[dict]:
    """Match only when both shot and impact have one candidate within tolerance.

    Multiple plausible events or competing shots are reported as ambiguous.
    This prevents treating an uncertain guess as an established association.
    """
    if not math.isfinite(tolerance_seconds) or tolerance_seconds <= 0:
        raise ValueError("Tolerance must be positive and finite")
    if not math.isfinite(clock_offset_seconds):
        raise ValueError("Clock offset must be finite")
    corrected_times = [shot.timestamp + timedelta(seconds=clock_offset_seconds) for shot in shots]
    # Search a time-sorted event index; large practice sessions do not
    # require comparing every imported shot with every recorded impact.
    indexed = sorted(candidates, key=lambda candidate: candidate.timestamp)
    timestamps = [candidate.timestamp for candidate in indexed]
    tolerance = timedelta(seconds=tolerance_seconds)
    possible = []
    for corrected in corrected_times:
        start = bisect_left(timestamps, corrected - tolerance)
        end = bisect_right(timestamps, corrected + tolerance)
        possible.append(sorted(
            indexed[start:end],
            key=lambda candidate: (abs((candidate.timestamp - corrected).total_seconds()),
                                   candidate.recording_file, candidate.event_index),
        ))
    event_uses = Counter(
        (candidate.recording_file, candidate.event_index)
        for matches in possible for candidate in matches
    )

    results = []
    for shot, corrected, matches in zip(shots, corrected_times, possible):
        records = [_candidate_record(candidate, corrected) for candidate in matches]
        if not matches:
            status = "unmatched"
        elif len(matches) == 1 and event_uses[(matches[0].recording_file, matches[0].event_index)] == 1:
            status = "matched"
        else:
            status = "ambiguous"
        results.append({
            "shot_id": shot.shot_id,
            "shot_utc": shot.timestamp.isoformat(),
            "corrected_shot_utc": corrected.isoformat(),
            "source_fields": shot.fields,
            "status": status,
            "match": records[0] if status == "matched" else None,
            "candidates": records,
        })
    return results


def build_report(shots_path: str | Path, recordings_dir: str | Path, *,
                 id_column: str = "shot_id", timestamp_column: str = "shot_utc",
                 event_source: str = "pressure_phase_estimate",
                 tolerance_seconds: float = 1.0, clock_offset_seconds: float = 0.0) -> dict:
    shots = load_imported_shots(shots_path, id_column, timestamp_column)
    candidates, skipped = scan_impacts(recordings_dir, event_source)
    associations = associate_shots(shots, candidates, tolerance_seconds, clock_offset_seconds)
    counts = Counter(item["status"] for item in associations)
    return {
        "schema_version": 1,
        "source": "trackman_offline_import",
        "input_file": Path(shots_path).name,
        "event_source": event_source,
        "tolerance_seconds": tolerance_seconds,
        "clock_offset_seconds": clock_offset_seconds,
        "counts": {status: counts[status] for status in ("matched", "ambiguous", "unmatched")},
        "recordings_skipped": skipped,
        "associations": associations,
    }


def write_association_report(report: dict, path: str | Path) -> None:
    """Write a new report without overwriting original data or prior results."""
    payload = json.dumps(report, indent=2, allow_nan=False)
    with Path(path).open("x", encoding="utf-8") as output:
        output.write(payload + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Associate normalized Trackman shot CSV with SwingLab recordings")
    parser.add_argument("shots_csv", type=Path, help="CSV with unique shot IDs and offset-aware ISO 8601 timestamps")
    parser.add_argument("recordings_dir", type=Path, help="Directory of SwingLab CSV recordings and metadata")
    parser.add_argument("--output", type=Path, required=True, help="New JSON association report")
    parser.add_argument("--id-column", default="shot_id")
    parser.add_argument("--timestamp-column", default="shot_utc")
    parser.add_argument("--event-source", choices=EVENT_SOURCES, default="pressure_phase_estimate")
    parser.add_argument("--tolerance-seconds", type=float, default=1.0)
    parser.add_argument("--clock-offset-seconds", type=float, default=0.0,
                        help="Known correction added to imported shot times")
    args = parser.parse_args()
    try:
        report = build_report(
            args.shots_csv, args.recordings_dir, id_column=args.id_column,
            timestamp_column=args.timestamp_column, event_source=args.event_source,
            tolerance_seconds=args.tolerance_seconds, clock_offset_seconds=args.clock_offset_seconds,
        )
        write_association_report(report, args.output)
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.output}: {report['counts']}")


if __name__ == "__main__":
    main()
