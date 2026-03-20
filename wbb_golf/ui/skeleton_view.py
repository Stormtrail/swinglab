"""Skeleton-only view: stick figure on a dark background (no camera feed).

Supports per-joint click-and-drag manipulation.  While a joint is being
dragged the live pose feed is paused; double-click the background to
return to live mode.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QCursor
from PySide6.QtCore import Qt, QPointF, Signal

from wbb_golf.camera.com_estimator import SEGMENTS, _get_point
from .camera_tab import _CONNECTIONS


# MediaPipe landmark names (indices 0-32)
_LANDMARK_NAMES: list[str] = [
    "nose",                                               # 0
    "left_eye_inner", "left_eye", "left_eye_outer",       # 1-3
    "right_eye_inner", "right_eye", "right_eye_outer",    # 4-6
    "left_ear", "right_ear",                              # 7-8
    "mouth_left", "mouth_right",                          # 9-10
    "left_shoulder", "right_shoulder",                     # 11-12
    "left_elbow", "right_elbow",                          # 13-14
    "left_wrist", "right_wrist",                          # 15-16
    "left_pinky", "right_pinky",                          # 17-18
    "left_index", "right_index",                          # 19-20
    "left_thumb", "right_thumb",                          # 21-22
    "left_hip", "right_hip",                              # 23-24
    "left_knee", "right_knee",                            # 25-26
    "left_ankle", "right_ankle",                          # 27-28
    "left_heel", "right_heel",                            # 29-30
    "left_foot_index", "right_foot_index",                # 31-32
]

# Indices of joints used in skeleton connections (the ones we draw)
_SKELETON_JOINT_INDICES: set[int] = set()
for _a, _b in _CONNECTIONS:
    _SKELETON_JOINT_INDICES.add(_a)
    _SKELETON_JOINT_INDICES.add(_b)

_HIT_RADIUS_PX = 12  # click catch radius in pixels


@dataclass
class MutableLandmark:
    """Lightweight mutable copy of a MediaPipe landmark."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    visibility: float = 1.0

    @classmethod
    def from_landmark(cls, lm) -> MutableLandmark:
        return cls(x=lm.x, y=lm.y, z=getattr(lm, "z", 0.0),
                   visibility=lm.visibility)


def _copy_landmarks(landmarks) -> list[MutableLandmark]:
    """Create a mutable deep copy of a landmarks list."""
    return [MutableLandmark.from_landmark(lm) for lm in landmarks]


class SkeletonView(QWidget):
    """Draws the MediaPipe skeleton on a plain dark background.

    Supports interactive per-joint dragging:
    - Click + drag a joint to reposition it.
    - While editing, live ``update_pose()`` calls are buffered.
    - Double-click the background to return to live mode.
    """

    _BG_COLOR = QColor(30, 30, 30)

    # Emitted as (joint_index, norm_x, norm_y) when user moves a joint
    joint_moved = Signal(int, float, float)
    # Emitted when entering/leaving edit mode
    edit_mode_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._landmarks = None
        self._skeleton_visible = True
        self._com_visible = True

        # Manipulation state
        self._edit_mode = False           # True while user is manipulating joints
        self._edited_landmarks = None     # mutable copy used during editing
        self._hovered_joint: int | None = None   # index of joint under cursor
        self._dragged_joint: int | None = None   # index of joint being dragged

        self.setMouseTracking(True)

    # -- public API ----------------------------------------------------------

    def update_pose(self, landmarks, pose_result=None) -> None:
        """Store latest landmarks and schedule a repaint.

        If in edit mode, the incoming data is ignored so the user's
        modifications are preserved.
        """
        if self._edit_mode:
            return
        self._landmarks = landmarks
        self.update()

    def set_skeleton_visible(self, visible: bool) -> None:
        self._skeleton_visible = visible
        self.update()

    def set_com_visible(self, visible: bool) -> None:
        self._com_visible = visible
        self.update()

    @property
    def is_editing(self) -> bool:
        return self._edit_mode

    def exit_edit_mode(self) -> None:
        """Programmatically leave edit mode and resume live updates."""
        if not self._edit_mode:
            return
        self._edit_mode = False
        self._edited_landmarks = None
        self._dragged_joint = None
        self.edit_mode_changed.emit(False)
        self.setCursor(QCursor(Qt.ArrowCursor))
        self.update()

    # -- active landmarks helper ---------------------------------------------

    def _active_landmarks(self):
        """Return the currently-displayed landmarks (edited or live)."""
        if self._edit_mode and self._edited_landmarks is not None:
            return self._edited_landmarks
        return self._landmarks

    # -- hit testing ---------------------------------------------------------

    def _hit_joint(self, pos_x: float, pos_y: float) -> int | None:
        """Return the index of the nearest visible joint within hit radius,
        or None."""
        lm = self._active_landmarks()
        if not lm:
            return None

        w = self.width()
        h = self.height()
        best_idx = None
        best_dist = _HIT_RADIUS_PX + 1

        for idx, pt in enumerate(lm):
            if pt.visibility <= 0.5:
                continue
            # Only hit-test joints that are part of the skeleton connections
            if idx not in _SKELETON_JOINT_INDICES:
                continue
            jx = pt.x * w
            jy = pt.y * h
            dist = math.hypot(pos_x - jx, pos_y - jy)
            if dist < best_dist:
                best_dist = dist
                best_idx = idx

        return best_idx

    # -- mouse events --------------------------------------------------------

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)

        joint = self._hit_joint(event.position().x(), event.position().y())
        if joint is None:
            return super().mousePressEvent(event)

        # Enter edit mode on first joint grab
        if not self._edit_mode:
            lm = self._landmarks
            if not lm:
                return
            self._edited_landmarks = _copy_landmarks(lm)
            self._edit_mode = True
            self.edit_mode_changed.emit(True)

        self._dragged_joint = joint
        self.setCursor(QCursor(Qt.ClosedHandCursor))
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        px = event.position().x()
        py = event.position().y()

        if self._dragged_joint is not None and self._edited_landmarks is not None:
            # Drag: update the joint position
            w = self.width()
            h = self.height()
            if w > 0 and h > 0:
                lm = self._edited_landmarks[self._dragged_joint]
                lm.x = max(0.0, min(1.0, px / w))
                lm.y = max(0.0, min(1.0, py / h))
                self.joint_moved.emit(self._dragged_joint, lm.x, lm.y)
                self.update()
            return

        # Hover detection
        joint = self._hit_joint(px, py)
        if joint != self._hovered_joint:
            self._hovered_joint = joint
            if joint is not None:
                self.setCursor(QCursor(Qt.OpenHandCursor))
            else:
                self.setCursor(QCursor(Qt.ArrowCursor))
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self._dragged_joint is not None:
            self._dragged_joint = None
            # Re-check hover
            joint = self._hit_joint(event.position().x(), event.position().y())
            self._hovered_joint = joint
            if joint is not None:
                self.setCursor(QCursor(Qt.OpenHandCursor))
            else:
                self.setCursor(QCursor(Qt.ArrowCursor))
            self.update()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        """Double-click on background exits edit mode."""
        if self._edit_mode:
            joint = self._hit_joint(event.position().x(), event.position().y())
            if joint is None:
                self.exit_edit_mode()
                return
        super().mouseDoubleClickEvent(event)

    # -- painting ------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Dark background
        painter.fillRect(self.rect(), self._BG_COLOR)

        lm = self._active_landmarks()
        if not lm:
            painter.end()
            return

        w = self.width()
        h = self.height()

        if self._skeleton_visible:
            self._draw_skeleton(painter, lm, w, h)

        if self._com_visible:
            self._draw_com_marker(painter, lm, w, h)

        # Edit mode indicator
        if self._edit_mode:
            self._draw_edit_indicator(painter)

        painter.end()

    def _draw_skeleton(self, painter: QPainter, landmarks, w: int, h: int) -> None:
        # Connection lines
        pen = QPen(QColor(0, 255, 128), 2)
        painter.setPen(pen)
        for i, j in _CONNECTIONS:
            if i < len(landmarks) and j < len(landmarks):
                a = landmarks[i]
                b = landmarks[j]
                if a.visibility > 0.5 and b.visibility > 0.5:
                    painter.drawLine(
                        int(a.x * w), int(a.y * h),
                        int(b.x * w), int(b.y * h),
                    )

        # Joint dots
        for idx, lm in enumerate(landmarks):
            if lm.visibility <= 0.5:
                continue
            if idx not in _SKELETON_JOINT_INDICES:
                continue

            x = int(lm.x * w)
            y = int(lm.y * h)

            is_dragged = (idx == self._dragged_joint)
            is_hovered = (idx == self._hovered_joint and not is_dragged)

            if is_dragged:
                # Dragged joint: larger, red with white outline
                painter.setPen(QPen(QColor(255, 255, 255), 2))
                painter.setBrush(QColor(255, 60, 60))
                painter.drawEllipse(x - 6, y - 6, 12, 12)
                # Draw joint name label
                self._draw_joint_label(painter, idx, x, y)
            elif is_hovered:
                # Hovered joint: cyan outline ring
                painter.setPen(QPen(QColor(0, 220, 255), 2))
                painter.setBrush(QColor(255, 255, 0))
                painter.drawEllipse(x - 5, y - 5, 10, 10)
                # Draw joint name label
                self._draw_joint_label(painter, idx, x, y)
            else:
                # Normal joint dot
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 255, 0))
                painter.drawEllipse(x - 3, y - 3, 6, 6)

    def _draw_joint_label(self, painter: QPainter, idx: int, x: int, y: int) -> None:
        """Draw the joint name near the joint position."""
        if idx >= len(_LANDMARK_NAMES):
            return
        name = _LANDMARK_NAMES[idx]

        font = QFont("Monospace", 8)
        font.setStyleHint(QFont.TypeWriter)
        painter.setFont(font)

        # Semi-transparent background for readability
        fm = painter.fontMetrics()
        text_w = fm.horizontalAdvance(name)
        text_h = fm.height()
        label_x = x + 10
        label_y = y - 10

        # Keep label inside widget bounds
        if label_x + text_w + 4 > self.width():
            label_x = x - text_w - 14
        if label_y - text_h < 0:
            label_y = y + text_h + 6

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 180))
        painter.drawRoundedRect(label_x - 2, label_y - text_h, text_w + 4, text_h + 2, 3, 3)

        painter.setPen(QColor(255, 255, 255))
        painter.drawText(label_x, label_y, name)

    def _draw_edit_indicator(self, painter: QPainter) -> None:
        """Show a small 'EDIT' badge in the top-right corner."""
        font = QFont("Monospace", 8)
        font.setBold(True)
        font.setStyleHint(QFont.TypeWriter)
        painter.setFont(font)

        text = "EDIT  dbl-click to exit"
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        margin = 6
        rx = self.width() - tw - margin - 8
        ry = margin

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(200, 60, 60, 200))
        painter.drawRoundedRect(rx - 4, ry, tw + 8, th + 4, 4, 4)

        painter.setPen(QColor(255, 255, 255))
        painter.drawText(rx, ry + th, text)

    def _draw_com_marker(self, painter: QPainter, landmarks, w: int, h: int) -> None:
        if not landmarks or len(landmarks) < 33:
            return

        total_mass = 0.0
        cx = cy = 0.0
        for prox_spec, dist_spec, mass_frac, com_frac in SEGMENTS:
            prox = _get_point(landmarks, prox_spec)
            dist = _get_point(landmarks, dist_spec)
            if prox is None or dist is None:
                return
            seg_x = prox[0] + com_frac * (dist[0] - prox[0])
            seg_y = prox[1] + com_frac * (dist[1] - prox[1])
            cx += mass_frac * seg_x
            cy += mass_frac * seg_y
            total_mass += mass_frac

        if total_mass == 0:
            return

        cx /= total_mass
        cy /= total_mass

        px = cx * w
        py = cy * h
        r = 8

        pen = QPen(QColor(255, 0, 255), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(QPointF(px - r, py), QPointF(px + r, py))
        painter.drawLine(QPointF(px, py - r), QPointF(px, py + r))
        painter.drawEllipse(QPointF(px, py), r, r)

        font = QFont("Monospace", 8)
        font.setStyleHint(QFont.TypeWriter)
        painter.setFont(font)
        painter.drawText(int(px + r + 3), int(py - 2), "CoM")
