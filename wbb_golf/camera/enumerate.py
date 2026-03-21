"""Enumerate available cameras using OpenCV."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("shanktuary.camera")


@dataclass
class CameraInfo:
    """Discovered camera device."""
    index: int
    name: str
    width: int = 0
    height: int = 0
    backend: int | None = None  # cv2 backend constant (CAP_MSMF, CAP_DSHOW, etc.)
    thumbnail: bytes | None = None  # JPEG-encoded preview frame (160x120)


def _grab_thumbnail(cv2, cap) -> bytes | None:
    """Read up to 3 frames and return a 160x120 JPEG thumbnail, or None."""
    frame = None
    for _ in range(3):
        try:
            ret, f = cap.read()
        except Exception:
            break
        if ret and f is not None and f.size > 0:
            frame = f
            break
    if frame is None:
        return None
    try:
        # Ensure frame is a valid 3-channel image before resize
        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.ndim == 3 and frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        elif frame.ndim != 3 or frame.shape[2] != 3:
            return None
        thumb = cv2.resize(frame, (160, 120), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            return bytes(buf)
    except Exception:
        pass
    return None


def enumerate_cameras(max_index: int = 10,
                      exclude_indices: set[int] | None = None) -> list[CameraInfo]:
    """Probe camera device indices and return available cameras.

    Parameters
    ----------
    exclude_indices:
        Device indices to skip entirely (e.g. cameras already in use).
        On Windows, opening an already-active camera steals the device
        handle and kills the active capture, so this is critical.
    """
    try:
        import cv2
    except ImportError:
        return []

    skip = exclude_indices or set()

    if sys.platform == "win32":
        return _enumerate_windows(cv2, max_index, skip)

    # Linux: use sysfs to find primary capture nodes only
    if sys.platform == "linux":
        return _enumerate_linux(cv2, max_index, skip)

    # Other platforms: default backend, probe all indices
    cameras: list[CameraInfo] = []
    log.info("Enumerating cameras (max_index=%d, backend=default)", max_index)

    for idx in range(max_index):
        if idx in skip:
            continue
        try:
            cap = cv2.VideoCapture(idx, cv2.CAP_ANY)
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                thumb = _grab_thumbnail(cv2, cap)
                label = f"Camera {idx}"
                log.info("  Found camera %d: %s (%dx%d)", idx, label, w, h)
                cameras.append(CameraInfo(index=idx, name=label, width=w, height=h, thumbnail=thumb))
                cap.release()
            else:
                cap.release()
        except Exception as exc:
            log.warning("  Camera %d: probe failed: %s", idx, exc)
            try:
                cap.release()
            except Exception:
                pass

    log.info("Camera enumeration complete: %d camera(s) found", len(cameras))
    return cameras


def _get_v4l2_capture_indices(max_index: int) -> list[tuple[int, str]]:
    """Return (device_index, device_name) for primary V4L2 capture nodes.

    On Linux each physical camera creates multiple /dev/video* nodes.
    Only the node whose sysfs ``index`` file reads ``0`` is the primary
    video capture node; the others are metadata / secondary nodes.
    """
    sysfs = Path("/sys/class/video4linux")
    if not sysfs.is_dir():
        # Fallback: return all indices with generic names
        return [(i, f"Camera {i}") for i in range(max_index)]

    result: list[tuple[int, str]] = []
    for entry in sorted(sysfs.iterdir()):
        # entry is e.g. /sys/class/video4linux/video0
        name = entry.name
        if not name.startswith("video"):
            continue
        try:
            dev_idx = int(name[len("video"):])
        except ValueError:
            continue
        if dev_idx >= max_index:
            continue
        # Only include nodes with sysfs index == 0 (primary capture node)
        index_file = entry / "index"
        try:
            sysfs_index = int(index_file.read_text().strip())
        except (OSError, ValueError):
            # If we can't read, include it as a candidate
            sysfs_index = 0
        if sysfs_index != 0:
            continue
        # Read the real device name
        name_file = entry / "name"
        try:
            dev_name = name_file.read_text().strip()
        except OSError:
            dev_name = f"Camera {dev_idx}"
        result.append((dev_idx, dev_name))

    return result


def _enumerate_linux(cv2, max_index: int, skip: set[int]) -> list[CameraInfo]:
    """Enumerate cameras on Linux using sysfs to skip metadata nodes."""
    cameras: list[CameraInfo] = []
    capture_nodes = _get_v4l2_capture_indices(max_index)
    log.info("Enumerating Linux cameras via sysfs: %d primary node(s)", len(capture_nodes))

    for idx, dev_name in capture_nodes:
        if idx in skip:
            log.info("  Skipping camera %d (already in use)", idx)
            continue
        try:
            cap = cv2.VideoCapture(idx, cv2.CAP_ANY)
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                thumb = _grab_thumbnail(cv2, cap)
                log.info("  Found camera %d: %s (%dx%d)", idx, dev_name, w, h)
                cameras.append(CameraInfo(
                    index=idx, name=dev_name, width=w, height=h, thumbnail=thumb,
                ))
                cap.release()
            else:
                cap.release()
        except Exception as exc:
            log.warning("  Camera %d (%s): probe failed: %s", idx, dev_name, exc)
            try:
                cap.release()
            except Exception:
                pass

    log.info("Camera enumeration complete: %d camera(s) found", len(cameras))
    return cameras


def _enumerate_windows(cv2, max_index: int, skip: set[int]) -> list[CameraInfo]:
    """Enumerate cameras on Windows with MSMF first, then DirectShow."""
    cameras: list[CameraInfo] = []
    msmf_indices: set[int] = set()

    # --- MSMF pass (preferred capture backend) ---
    log.info("Enumerating cameras with MSMF (max_index=%d, skip=%s)", max_index, skip)
    for idx in range(max_index):
        if idx in skip:
            log.info("  Skipping camera %d (already in use)", idx)
            continue
        try:
            cap = cv2.VideoCapture(idx, cv2.CAP_MSMF)
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                thumb = _grab_thumbnail(cv2, cap)
                label = f"Camera {idx}"
                log.info("  Found MSMF camera %d: (%dx%d)", idx, w, h)
                cameras.append(CameraInfo(
                    index=idx, name=label, width=w, height=h,
                    backend=cv2.CAP_MSMF, thumbnail=thumb,
                ))
                msmf_indices.add(idx)
                cap.release()
            else:
                cap.release()
        except Exception as exc:
            log.warning("  Camera %d: MSMF probe failed: %s", idx, exc)
            try:
                cap.release()
            except Exception:
                pass

    # --- DirectShow pass (for cameras MSMF can't open) ---
    log.info("Checking DirectShow for additional cameras")
    for idx in range(max_index):
        if idx in skip:
            continue
        try:
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if cap.isOpened():
                if idx not in msmf_indices:
                    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    thumb = _grab_thumbnail(cv2, cap)
                    label = f"Camera {idx} (DirectShow)"
                    log.info("  Found DirectShow-only camera %d: (%dx%d)", idx, w, h)
                    cameras.append(CameraInfo(
                        index=idx, name=label, width=w, height=h,
                        backend=cv2.CAP_DSHOW, thumbnail=thumb,
                    ))
                cap.release()
            else:
                cap.release()
        except Exception as exc:
            log.warning("  Camera %d: DirectShow probe failed: %s", idx, exc)
            try:
                cap.release()
            except Exception:
                pass

    log.info("Camera enumeration complete: %d camera(s) found", len(cameras))
    return cameras
