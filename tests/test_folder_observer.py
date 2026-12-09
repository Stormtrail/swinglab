"""Tests for the ReplayFolderObserver."""

import os
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from wbb_golf.recording.folder_observer import ReplayFolderObserver


@pytest.fixture(scope="module")
def qapp():
    """Ensure a QApplication exists for signal/slot and timer tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture()
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    return str(d)


class TestReplayFolderObserver:
    def test_start_stop(self, qapp, data_dir):
        obs = ReplayFolderObserver(data_dir)
        assert not obs.active
        obs.start()
        assert obs.active
        obs.stop()
        assert not obs.active

    def test_ignores_existing_files(self, qapp, data_dir):
        """Files present before start() should not trigger the signal."""
        # Create a file before starting
        csv_path = os.path.join(data_dir, "swing_20260101_120000.csv")
        with open(csv_path, "w") as f:
            f.write("timestamp,cop_x\n1.0,0.5\n")

        obs = ReplayFolderObserver(data_dir)
        received = []
        obs.new_recording.connect(received.append)
        obs.start()

        # Process events briefly
        qapp.processEvents()
        assert received == []
        obs.stop()

    def test_detects_new_csv(self, qapp, data_dir):
        """A new swing_*.csv file should emit new_recording after debounce."""
        obs = ReplayFolderObserver(data_dir)
        received = []
        obs.new_recording.connect(received.append)
        obs.start()

        # Write a new recording file
        csv_path = os.path.join(data_dir, "swing_20260330_140000.csv")
        with open(csv_path, "w") as f:
            f.write("timestamp,cop_x\n1.0,0.5\n")

        # Process events and wait for debounce
        deadline = time.monotonic() + 3.0
        while not received and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.05)

        assert len(received) == 1
        assert received[0] == csv_path
        obs.stop()

    def test_ignores_non_csv_files(self, qapp, data_dir):
        """Non-CSV files (e.g. .mp4) should not trigger the signal."""
        obs = ReplayFolderObserver(data_dir)
        received = []
        obs.new_recording.connect(received.append)
        obs.start()

        # Write a non-CSV file
        mp4_path = os.path.join(data_dir, "swing_20260330_140000.mp4")
        with open(mp4_path, "wb") as f:
            f.write(b"\x00" * 100)

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.05)

        assert received == []
        obs.stop()

    def test_ignores_empty_csv(self, qapp, data_dir):
        """An empty CSV file should not trigger the signal."""
        obs = ReplayFolderObserver(data_dir)
        received = []
        obs.new_recording.connect(received.append)
        obs.start()

        csv_path = os.path.join(data_dir, "swing_20260330_150000.csv")
        with open(csv_path, "w") as f:
            pass  # empty file

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.05)

        assert received == []
        obs.stop()

    def test_no_signal_after_stop(self, qapp, data_dir):
        """After stop(), new files should not trigger the signal."""
        obs = ReplayFolderObserver(data_dir)
        received = []
        obs.new_recording.connect(received.append)
        obs.start()
        obs.stop()

        csv_path = os.path.join(data_dir, "swing_20260330_160000.csv")
        with open(csv_path, "w") as f:
            f.write("timestamp,cop_x\n1.0,0.5\n")

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.05)

        assert received == []


def test_new_capture_emits_only_after_finalized(qapp, data_dir):
    from wbb_golf.board.base import SensorReading
    from wbb_golf.processing.cop import CoPCalculator
    from wbb_golf.recording.recorder import SwingRecorder

    obs = ReplayFolderObserver(data_dir)
    received = []
    obs.new_recording.connect(received.append)
    obs.start()
    recorder = SwingRecorder(data_dir)
    path = recorder.start()
    recorder.write(CoPCalculator().compute(SensorReading(20,20,20,20,1)))
    recorder._file.flush()
    obs._on_dir_changed(data_dir)
    obs._emit_pending()
    obs._emit_pending()
    assert received == []
    recorder.stop()
    obs._emit_pending()
    assert received == [path]
    obs._emit_pending()
    assert received == [path]
    obs.stop()
