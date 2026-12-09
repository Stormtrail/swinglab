"""Offline shot matching against actual SwingLab synchronization sidecars."""

import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

from wbb_golf.board.base import SensorReading
from wbb_golf.launch_monitor.trackman_association import (
    build_report, load_imported_shots, parse_utc,
)
from wbb_golf.processing.cop import CoPCalculator
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.recording.synchronization import ClockAnchor, sync_metadata_path


@pytest.fixture
def recordings(tmp_path, monkeypatch):
    directory = tmp_path / "recordings"
    directory.mkdir()
    anchor = ClockAnchor("2026-12-09T18:00:00+00:00", 100.0, 0.0001)
    monkeypatch.setattr(ClockAnchor, "capture", lambda: anchor)
    monkeypatch.setattr("wbb_golf.recording.recorder.time.monotonic", lambda: 110.0)
    calc = CoPCalculator()

    def create(events, *, stop=True):
        recorder = SwingRecorder(str(directory))
        path = recorder.start()
        recorder.write(calc.compute(SensorReading(20, 20, 20, 20, 99.0)))
        for timestamp in events:
            recorder.write(calc.compute(SensorReading(20, 20, 20, 20, timestamp)), impact_detected=True)
        recorder.write(calc.compute(SensorReading(20, 20, 20, 20, 109.0)))
        recorder.add_event("trigger", "audio_threshold", 102.1)
        if stop:
            recorder.stop()
        else:
            # Simulate an interrupted capture whose sidecar has no stop time.
            recorder._file.close()
        return Path(path)

    first = create([102.0, 106.0])
    no_impact = create([])
    unfinished = create([104.0], stop=False)
    (directory / "swing_old.csv").write_text("timestamp\n1\n", encoding="utf-8")
    invalid = directory / "swing_corrupt.csv"
    invalid.touch()
    sync_metadata_path(invalid).write_text("not JSON", encoding="utf-8")
    return directory, first, no_impact, unfinished


def write_shots(path, rows, headers=("shot_id", "shot_utc", "ball_speed_mph")):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def test_unique_matches_and_skipped_recordings(recordings, tmp_path):
    directory, first, no_impact, unfinished = recordings
    source = write_shots(tmp_path / "shots.csv", [
        ("a", "2026-12-09T10:00:02.100-08:00", "147.5"),
        ("b", "2026-12-09T18:00:06Z", "150"),
        ("c", "2026-12-09T18:00:30Z", "151"),
    ])
    report = build_report(source, directory)
    assert report["counts"] == {"matched": 2, "ambiguous": 0, "unmatched": 1}
    a, b, c = report["associations"]
    assert a["match"]["recording_file"] == b["match"]["recording_file"] == first.name
    assert a["match"]["event_index"] != b["match"]["event_index"]
    assert a["match"]["delta_seconds"] == pytest.approx(-0.1)
    assert a["match"]["offset_from_first_sample_s"] == 3.0
    assert a["source_fields"]["ball_speed_mph"] == "147.5"
    assert c["match"] is None and c["candidates"] == []
    reasons = {item["recording_file"]: item["reason"] for item in report["recordings_skipped"]}
    assert reasons == {
        "swing_old.csv": "missing_metadata",
        "swing_corrupt.csv": "invalid_metadata",
        no_impact.name: "no_matching_events",
        unfinished.name: "unfinished_recording",
    }


def test_competing_shots_and_multiple_candidates_are_ambiguous(recordings, tmp_path):
    directory, *_ = recordings
    source = write_shots(tmp_path / "shots.csv", [
        ("a", "2026-12-09T18:00:02Z", "1"),
        ("b", "2026-12-09T18:00:04Z", "2"),
        ("c", "2026-12-09T18:00:06Z", "3"),
    ])
    report = build_report(source, directory, tolerance_seconds=2.1)
    assert report["counts"] == {"matched": 0, "ambiguous": 3, "unmatched": 0}
    a, b, c = report["associations"]
    assert len(a["candidates"]) == len(c["candidates"]) == 1
    assert len(b["candidates"]) == 2
    assert all(item["match"] is None for item in (a, b, c))


def test_explicit_clock_offset_and_column_mapping(recordings, tmp_path):
    directory, first, *_ = recordings
    source = write_shots(tmp_path / "export.csv", [
        ("shot", "2026-12-09T18:00:00.200Z", "142"),
    ], headers=("Shot ID", "Timestamp", "Speed"))
    report = build_report(source, directory, id_column="Shot ID", timestamp_column="Timestamp",
                          tolerance_seconds=0.5, clock_offset_seconds=1.8)
    item = report["associations"][0]
    assert item["match"]["recording_file"] == first.name
    assert item["corrected_shot_utc"] == "2026-12-09T18:00:02+00:00"
    assert item["match"]["delta_seconds"] == 0.0
    assert item["source_fields"]["Speed"] == "142"


def test_event_source_is_explicit(recordings, tmp_path):
    directory, *_ = recordings
    source = write_shots(tmp_path / "shots.csv", [
        ("a", "2026-12-09T18:00:02.100Z", "1"),
    ])
    report = build_report(source, directory, event_source="audio_threshold", tolerance_seconds=0.2)
    # Both completed recordings have audio receipt events at the same time.
    result = report["associations"][0]
    assert result["status"] == "ambiguous"
    assert all(c["event_source"] == "audio_threshold" for c in result["candidates"])


@pytest.mark.parametrize("timestamp", ["2026-12-09T10:00:00", "not a date", ""])
def test_rejects_unknown_timezone_or_invalid_time(timestamp):
    with pytest.raises(ValueError):
        parse_utc(timestamp)


def test_rejects_duplicate_shot_ids(tmp_path):
    source = write_shots(tmp_path / "shots.csv", [
        ("a", "2026-12-09T18:00:00Z", "1"),
        ("a", "2026-12-09T18:00:01Z", "2"),
    ])
    with pytest.raises(ValueError, match="unique"):
        load_imported_shots(source)


def test_rejects_missing_columns(tmp_path):
    source = write_shots(tmp_path / "shots.csv", [("id", "2026-12-09T18:00:00Z", "1")],
                         headers=("other", "some_time", "speed"))
    with pytest.raises(ValueError, match="needs columns"):
        load_imported_shots(source)


@pytest.mark.parametrize("tolerance", [0.0, -1.0, float("inf")])
def test_invalid_tolerance_is_rejected(recordings, tmp_path, tolerance):
    directory, *_ = recordings
    source = write_shots(tmp_path / "shots.csv", [])
    with pytest.raises(ValueError, match="Tolerance"):
        build_report(source, directory, tolerance_seconds=tolerance)


def test_cli_writes_report_without_overwriting(recordings, tmp_path):
    directory, first, *_ = recordings
    source = write_shots(tmp_path / "shots.csv", [
        ("shot", "2026-12-09T18:00:02Z", "147.5"),
    ])
    source_data = source.read_bytes()
    csv_data = first.read_bytes()
    meta_data = sync_metadata_path(first).read_bytes()
    output = tmp_path / "associations.json"
    args = [
        sys.executable, "-B", "-m", "wbb_golf.launch_monitor.trackman_association",
        str(source), str(directory), "--output", str(output),
    ]
    first_run = subprocess.run(args, capture_output=True, text=True)
    assert first_run.returncode == 0, first_run.stderr
    assert json.loads(output.read_text(encoding="utf-8"))["counts"]["matched"] == 1
    report_data = output.read_bytes()
    repeat = subprocess.run(args, capture_output=True, text=True)
    assert repeat.returncode != 0
    assert output.read_bytes() == report_data
    assert source.read_bytes() == source_data
    assert first.read_bytes() == csv_data
    assert sync_metadata_path(first).read_bytes() == meta_data


def test_association_dialog_maps_and_reviews_shots(recordings, tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QFileDialog
    from wbb_golf.ui.trackman_association_dialog import TrackmanAssociationDialog

    app = QApplication.instance() or QApplication([])
    directory, matched_recording, *_ = recordings
    source = write_shots(tmp_path / "ui_shots.csv", [
        ("a", "2026-12-09T18:00:02Z", "145"),
        ("b", "2026-12-09T18:00:06Z", "150"),
        ("c", "2026-12-09T18:00:06.1Z", "151"),
        ("d", "2026-12-09T18:00:30Z", "152"),
    ], headers=("Shot ID", "Time", "Speed"))
    dialog = TrackmanAssociationDialog()
    dialog._recordings_dir.setText(str(directory))
    dialog.load_shot_file(str(source))
    assert not dialog._associate_btn.isEnabled()
    dialog._id_column.setCurrentIndex(dialog._id_column.findData("Shot ID"))
    dialog._time_column.setCurrentIndex(dialog._time_column.findData("Time"))
    assert dialog._associate_btn.isEnabled()
    dialog._associate()
    assert dialog._report["counts"] == {"matched": 1, "ambiguous": 2, "unmatched": 1}
    assert dialog._table.rowCount() == 4
    dialog._table.selectRow(1)
    assert not dialog._open_btn.isEnabled()
    assert "Candidate events:" in dialog._details.toPlainText()
    dialog._table.selectRow(3)
    assert not dialog._open_btn.isEnabled()
    dialog._table.selectRow(0)
    assert dialog._open_btn.isEnabled()
    assert "Speed: 145" in dialog._details.toPlainText()
    output = tmp_path / "ui_report.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(output), ""))
    dialog._save()
    assert json.loads(output.read_text(encoding="utf-8"))["counts"]["matched"] == 1
    before = output.read_bytes()
    dialog._save()
    assert output.read_bytes() == before
    dialog._open_selected()
    assert dialog.selected_csv_path == str(matched_recording)
    dialog.close()


def test_association_controls_invalidate_old_matches(recordings, tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from wbb_golf.ui.trackman_association_dialog import TrackmanAssociationDialog

    app = QApplication.instance() or QApplication([])
    directory, *_ = recordings
    source = write_shots(tmp_path / "mapped.csv", [
        ("a", "2026-12-09T18:00:02Z", "145"),
    ])
    dialog = TrackmanAssociationDialog()
    dialog._recordings_dir.setText(str(directory))
    dialog.load_shot_file(str(source))
    dialog._associate()
    assert dialog._open_btn.isEnabled()
    dialog._offset.setValue(3.0)
    assert dialog._report is None
    assert not dialog._save_btn.isEnabled()
    assert not dialog._open_btn.isEnabled()
    assert dialog._table.rowCount() == 0
    dialog.close()
