"""UDP listener for Nova launch monitor shot trigger broadcasts."""

from __future__ import annotations

import socket
import time

from PySide6.QtCore import QThread, Signal


class NovaUDPTriggerThread(QThread):
    """Listens for UDP broadcast packets on port 8875.

    The Nova launch monitor sends a broadcast packet ~1.5 s after a confirmed
    shot.  We ignore the packet contents — any data on this port is treated as
    a trigger event.
    """

    trigger_received = Signal()
    trigger_timestamped = Signal(float)
    error = Signal(str)

    PORT = 8875

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._running = False

    def run(self) -> None:
        self._running = True
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.settimeout(0.5)
            sock.bind(("", self.PORT))
        except OSError as exc:
            self.error.emit(f"UDP trigger port {self.PORT}: {exc}")
            return

        try:
            while self._running:
                try:
                    sock.recvfrom(1024)
                    if self._running:
                        self.trigger_timestamped.emit(time.monotonic())
                        self.trigger_received.emit()
                except socket.timeout:
                    continue
        finally:
            sock.close()

    def stop(self) -> None:
        """Signal the thread to stop and wait for it."""
        self._running = False
        self.wait(5000)
