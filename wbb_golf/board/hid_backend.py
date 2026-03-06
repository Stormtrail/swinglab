"""Wii Balance Board backend using hidapi (cross-platform, primarily for Windows)."""

import struct
import time

import hid

from .base import BoardBackend, SensorReading

# Nintendo Wii Balance Board USB HID identifiers
WBB_VID = 0x057E
WBB_PID = 0x0306

# HID output reports
REPORT_SET_MODE = bytes([0x12, 0x04, 0x32])  # continuous, buttons + extension
REPORT_LED1_ON = bytes([0x11, 0x10])          # LED 1 on

# Input report ID for buttons + 8-byte extension
REPORT_ID_EXT = 0x32
REPORT_LEN_EXT = 4 + 8  # 1 report-id + 2 buttons + 1 padding(?) + 8 extension (varies by OS)


def _parse_extension(data: bytes) -> SensorReading:
    """Parse 8 extension bytes into a SensorReading.

    Extension layout (big-endian uint16 each):
        bytes 0-1: top_right
        bytes 2-3: bottom_right
        bytes 4-5: top_left
        bytes 6-7: bottom_left
    """
    tr, br, tl, bl = struct.unpack(">HHHH", data[:8])
    return SensorReading(
        top_left=float(tl),
        top_right=float(tr),
        bottom_left=float(bl),
        bottom_right=float(br),
        timestamp=time.monotonic(),
    )


class HidBackend(BoardBackend):
    """Reads the Wii Balance Board as an HID device via hidapi."""

    def __init__(self) -> None:
        self._device: hid.device | None = None

    def open(self) -> None:
        self._device = hid.device()
        try:
            self._device.open(WBB_VID, WBB_PID)
        except IOError as e:
            self._device = None
            raise RuntimeError(
                "Wii Balance Board not found via HID. "
                "Make sure it is paired in your OS Bluetooth settings and connected. "
                f"({e})"
            ) from e

        self._device.set_nonblocking(1)

        # Set reporting mode: continuous, buttons + extension bytes
        self._send_report(REPORT_SET_MODE)
        # Turn on LED 1 as visual feedback
        self._send_report(REPORT_LED1_ON)

    def _send_report(self, data: bytes) -> None:
        """Send an output report, adding a 0x00 report-ID prefix for Windows."""
        if self._device is None:
            return
        # hidapi on Windows requires a leading report-ID byte (0x00 for no ID)
        padded = b"\x00" + data
        self._device.write(padded)

    def close(self) -> None:
        if self._device:
            self._device.close()
            self._device = None

    @property
    def is_open(self) -> bool:
        return self._device is not None

    def read(self) -> SensorReading | None:
        """Non-blocking read. Returns a SensorReading if data available, else None."""
        if self._device is None:
            return None

        data = self._device.read(64)
        if not data:
            return None

        # data[0] is the report ID
        report_id = data[0]
        if report_id != REPORT_ID_EXT:
            return None

        # Skip 2 button bytes → extension starts at offset 3
        if len(data) < 11:  # 1 report-id + 2 buttons + 8 extension
            return None

        extension = bytes(data[3:11])
        return _parse_extension(extension)
