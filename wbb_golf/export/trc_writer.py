"""TRC (Track Row Column) writer for Kinovea / OpenSim interoperability.

Writes MediaPipe pose landmarks from BufferedFrame sequences into the
standard .trc marker format used by Kinovea's Sports2D analysis and OpenSim.

Coordinate transform: MediaPipe world landmarks (meters, Y-down) →
TRC convention (millimeters, Y-up).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..camera.frame_buffer import BufferedFrame

# MediaPipe Pose 33-landmark names (index order)
LANDMARK_NAMES: list[str] = [
    "nose",
    "left_eye_inner",
    "left_eye",
    "left_eye_outer",
    "right_eye_inner",
    "right_eye",
    "right_eye_outer",
    "left_ear",
    "right_ear",
    "mouth_left",
    "mouth_right",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_pinky",
    "right_pinky",
    "left_index",
    "right_index",
    "left_thumb",
    "right_thumb",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
    "left_heel",
    "right_heel",
    "left_foot_index",
    "right_foot_index",
]

NUM_MARKERS = len(LANDMARK_NAMES)  # 33


def _to_trc_coords(lm) -> tuple[str, str, str]:
    """Convert a single MediaPipe world landmark to TRC (mm, Y-up).

    MediaPipe world landmarks: x right, y down, z toward camera (meters).
    TRC convention: x right, y up, z forward (millimeters).
    """
    x = lm.x * 1000.0
    y = -lm.y * 1000.0
    z = -lm.z * 1000.0
    return f"{x:.4f}", f"{y:.4f}", f"{z:.4f}"


class TRCWriter:
    """Writes a list of BufferedFrames to a .trc file."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def write(
        self,
        frames: list[BufferedFrame],
        timestamp_tag: str,
        camera_suffix: str = "",
        fps: float = 30.0,
    ) -> str | None:
        """Write frames to a .trc file and return the path.

        Returns ``None`` if no frames contain world landmarks.
        """
        # Filter to frames that actually have world landmarks
        valid = [f for f in frames if f.world_landmarks and len(f.world_landmarks) >= NUM_MARKERS]
        if not valid:
            return None

        os.makedirs(self._data_dir, exist_ok=True)
        filename = f"swing_{timestamp_tag}{camera_suffix}.trc"
        path = os.path.join(self._data_dir, filename)

        num_frames = len(valid)

        with open(path, "w", newline="") as fh:
            # Line 1: file type header
            fh.write(f"PathFileType\t4\t(X/Y/Z)\t{filename}\n")

            # Line 2: metric names
            fh.write("DataRate\tCameraRate\tNumFrames\tNumMarkers\t"
                     "Units\tOrigDataRate\tOrigDataStartFrame\tOrigNumFrames\n")

            # Line 3: metric values
            fh.write(f"{fps:.3f}\t{fps:.3f}\t{num_frames}\t{NUM_MARKERS}\t"
                     f"mm\t{fps:.3f}\t1\t{num_frames}\n")

            # Line 4: marker names header
            marker_header = "Frame#\tTime"
            for name in LANDMARK_NAMES:
                marker_header += f"\t{name}\t\t"
            fh.write(marker_header.rstrip() + "\n")

            # Line 5: axis labels
            axis_row = "\t"
            for i in range(1, NUM_MARKERS + 1):
                axis_row += f"\tX{i}\tY{i}\tZ{i}"
            fh.write(axis_row + "\n")

            # Line 6: blank separator
            fh.write("\n")

            # Data rows
            t0 = valid[0].timestamp
            for i, frame in enumerate(valid):
                row = [str(i + 1), f"{frame.timestamp - t0:.4f}"]
                for lm in frame.world_landmarks[:NUM_MARKERS]:
                    row.extend(_to_trc_coords(lm))
                fh.write("\t".join(row) + "\n")

        return path
