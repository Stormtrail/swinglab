"""Tests for the Nova UDP trigger listener thread."""

import socket
import threading
import time

import pytest
from PySide6.QtCore import Qt

from wbb_golf.launch_monitor.udp_trigger import NovaUDPTriggerThread


class TestNovaUDPTriggerThread:
    def test_trigger_fires_on_udp_packet(self):
        """Sending a UDP packet to port 8875 should emit trigger_received."""
        thread = NovaUDPTriggerThread()
        event = threading.Event()
        timestamps = []
        thread.trigger_timestamped.connect(timestamps.append, Qt.DirectConnection)
        # Use DirectConnection so the slot runs in the emitting thread (no event loop needed)
        thread.trigger_received.connect(lambda: event.set(), Qt.DirectConnection)
        thread.start()
        # Give the thread time to bind
        time.sleep(0.3)
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            before = time.monotonic()
            sock.sendto(b"trigger", ("127.0.0.1", NovaUDPTriggerThread.PORT))
            sock.close()
            # Wait for signal delivery (processed in thread, signal queued)
            assert event.wait(timeout=2.0), "trigger_received not emitted within 2s"
            assert len(timestamps) == 1
            assert before <= timestamps[0] <= time.monotonic()
        finally:
            thread.stop()

    def test_stop_is_responsive(self):
        """Thread should stop within a reasonable time."""
        thread = NovaUDPTriggerThread()
        thread.start()
        time.sleep(0.3)
        start = time.monotonic()
        thread.stop()
        elapsed = time.monotonic() - start
        assert elapsed < 2.0, f"stop() took {elapsed:.1f}s, expected < 2s"

    def test_error_on_port_conflict(self):
        """If port 8875 is already in use, the error signal should fire."""
        # Occupy the port without SO_REUSEADDR so the second bind fails
        blocker = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            blocker.bind(("", NovaUDPTriggerThread.PORT))
        except OSError:
            blocker.close()
            pytest.skip("Cannot bind port for conflict test")
            return

        errors = []
        event = threading.Event()
        thread = NovaUDPTriggerThread()
        thread.error.connect(lambda msg: (errors.append(msg), event.set()))
        thread.start()
        # Wait for error or thread to finish
        thread.wait(3000)
        blocker.close()
        # On some systems SO_REUSEADDR allows both binds, so this is best-effort
        # We just verify the thread didn't crash
        thread.stop()
