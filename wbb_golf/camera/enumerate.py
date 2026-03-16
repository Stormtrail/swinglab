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
    backend: int | None = None  # cv2 backend constant (CAP_MSMF, CAP_DSHOW, etc.)


def enumerate_cameras(max_index: int = 10) -> list[CameraInfo]:
    """Probe camera device indices and return available cameras.

    On Windows, enumerates with MSMF first (preferred capture backend),
    then adds DirectShow-only cameras.  This ensures the indices shown
    to the user match the backend that will actually be used for capture.
    """
    try:
        import cv2
    except ImportError:
        return []

    if sys.platform == "win32":
        return _enumerate_windows(cv2, max_index)

    # Non-Windows: default backend
    cameras: list[CameraInfo] = []
    log.info("Enumerating cameras (max_index=%d, backend=default)", max_index)

    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, cv2.CAP_ANY)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            label = f"Camera {idx}"
            log.info("  Found camera %d: %s (%dx%d)", idx, label, w, h)
            cameras.append(CameraInfo(index=idx, name=label, width=w, height=h))
            cap.release()
        else:
            cap.release()

    log.info("Camera enumeration complete: %d camera(s) found", len(cameras))
    return cameras


def _enumerate_windows(cv2, max_index: int) -> list[CameraInfo]:
    """Enumerate cameras on Windows with MSMF first, then DirectShow."""
    cameras: list[CameraInfo] = []
    msmf_indices: set[int] = set()

    # --- MSMF pass (preferred capture backend) ---
    log.info("Enumerating cameras with MSMF (max_index=%d)", max_index)
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, cv2.CAP_MSMF)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            label = f"Camera {idx}"
            log.info("  Found MSMF camera %d: (%dx%d)", idx, w, h)
            cameras.append(CameraInfo(
                index=idx, name=label, width=w, height=h,
                backend=cv2.CAP_MSMF,
            ))
            msmf_indices.add(idx)
            cap.release()
        else:
            cap.release()

    # --- DirectShow pass (for cameras MSMF can't open) ---
    log.info("Checking DirectShow for additional cameras")
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if cap.isOpened():
            if idx not in msmf_indices:
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                label = f"Camera {idx} (DirectShow)"
                log.info("  Found DirectShow-only camera %d: (%dx%d)", idx, w, h)
                cameras.append(CameraInfo(
                    index=idx, name=label, width=w, height=h,
                    backend=cv2.CAP_DSHOW,
                ))
            cap.release()
        else:
            cap.release()

    log.info("Camera enumeration complete: %d camera(s) found", len(cameras))
    return cameras
