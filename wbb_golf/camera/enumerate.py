"""Enumerate available cameras using OpenCV."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

log = logging.getLogger("shanktuary.camera")


@dataclass
class CameraInfo:
    """Discovered camera device."""
    index: int
    name: str
    width: int = 0
    height: int = 0


def enumerate_cameras(max_index: int = 10) -> list[CameraInfo]:
    """Probe camera device indices and return available cameras.

    On Windows, also tries to get the camera name via DirectShow.
    Falls back to generic names if the backend doesn't provide names.
    """
    try:
        import cv2
    except ImportError:
        return []

    cameras: list[CameraInfo] = []

    # On Windows, use DirectShow backend for better device names
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    log.info("Enumerating cameras (max_index=%d, backend=%s)",
             max_index, "DirectShow" if sys.platform == "win32" else "default")

    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, backend)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

            # Try to get backend-reported name
            name = cap.getBackendName()
            label = f"Camera {idx}"
            if name and name != "unknown":
                label = f"Camera {idx} ({name})"

            # On Windows with DirectShow, try reading a friendlier name
            if sys.platform == "win32":
                friendly = _get_windows_camera_name(idx)
                if friendly:
                    label = f"{friendly} (#{idx})"

            log.info("  Found camera %d: %s (%dx%d)", idx, label, w, h)
            cameras.append(CameraInfo(index=idx, name=label, width=w, height=h))
            cap.release()
        else:
            cap.release()

    log.info("Camera enumeration complete: %d camera(s) found", len(cameras))
    return cameras


def _get_windows_camera_name(index: int) -> str | None:
    """Try to get a friendly camera name on Windows via WMI or registry."""
    try:
        import subprocess
        ps_cmd = (
            "Get-CimInstance Win32_PnPEntity | "
            "Where-Object { $_.PNPClass -eq 'Camera' -or $_.PNPClass -eq 'Image' } | "
            "Select-Object -ExpandProperty Name"
        )
        kwargs = {"capture_output": True, "text": True, "timeout": 5}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            **kwargs,
        )
        if result.returncode == 0:
            names = [n.strip() for n in result.stdout.strip().splitlines() if n.strip()]
            if index < len(names):
                return names[index]
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass
    return None
