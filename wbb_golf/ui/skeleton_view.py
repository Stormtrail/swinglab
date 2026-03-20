"""Skeleton-only view: stick figure on a dark background (no camera feed).

Displays the MediaPipe skeleton with elbow and wrist angle arcs when a
``GolfPoseResult`` is provided via ``update_pose()``.
"""

from __future__ import annotations

import math

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QPen, QColor, QFont
from PySide6.QtCore import Qt, QPointF, QRectF

from wbb_golf.camera.com_estimator import SEGMENTS, _get_point
from .camera_tab import _CONNECTIONS


# MediaPipe landmark indices for angle display
_LEFT_SHOULDER = 11
_RIGHT_SHOULDER = 12
_LEFT_ELBOW = 13
_RIGHT_ELBOW = 14
_LEFT_WRIST = 15
_RIGHT_WRIST = 16
_LEFT_INDEX = 19
_RIGHT_INDEX = 20

# Indices of joints used in skeleton connections (the ones we draw)
_SKELETON_JOINT_INDICES: set[int] = set()
for _a, _b in _CONNECTIONS:
    _SKELETON_JOINT_INDICES.add(_a)
    _SKELETON_JOINT_INDICES.add(_b)

# Angle arc display settings
_ARC_RADIUS = 20  # pixels
_ARC_COLOR_ELBOW = QColor(0, 200, 255, 200)   # cyan
_ARC_COLOR_WRIST = QColor(255, 180, 0, 200)   # orange

# Pairs: (vertex_idx, arm_a_idx, arm_b_idx, result_field, color)
_ANGLE_JOINTS = [
    (_LEFT_ELBOW, _LEFT_SHOULDER, _LEFT_WRIST, "left_elbow_angle_deg", _ARC_COLOR_ELBOW),
    (_RIGHT_ELBOW, _RIGHT_SHOULDER, _RIGHT_WRIST, "right_elbow_angle_deg", _ARC_COLOR_ELBOW),
    (_LEFT_WRIST, _LEFT_ELBOW, _LEFT_INDEX, "left_wrist_angle_deg", _ARC_COLOR_WRIST),
    (_RIGHT_WRIST, _RIGHT_ELBOW, _RIGHT_INDEX, "right_wrist_angle_deg", _ARC_COLOR_WRIST),
]


class SkeletonView(QWidget):
    """Draws the MediaPipe skeleton on a plain dark background.

    When a ``GolfPoseResult`` is supplied, elbow and wrist angles are
    drawn as arcs and numeric readouts at the corresponding joints.
    """

    _BG_COLOR = QColor(30, 30, 30)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._landmarks = None
        self._pose_result = None
        self._skeleton_visible = True
        self._com_visible = True

    # -- public API ----------------------------------------------------------

    def update_pose(self, landmarks, pose_result=None) -> None:
        """Store latest landmarks and pose result, schedule a repaint."""
        self._landmarks = landmarks
        self._pose_result = pose_result
        self.update()

    def set_skeleton_visible(self, visible: bool) -> None:
        self._skeleton_visible = visible
        self.update()

    def set_com_visible(self, visible: bool) -> None:
        self._com_visible = visible
        self.update()

    # -- painting ------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Dark background
        painter.fillRect(self.rect(), self._BG_COLOR)

        lm = self._landmarks
        if not lm:
            painter.end()
            return

        w = self.width()
        h = self.height()

        if self._skeleton_visible:
            self._draw_skeleton(painter, lm, w, h)
            if self._pose_result is not None:
                self._draw_angle_arcs(painter, lm, w, h, self._pose_result)

        if self._com_visible:
            self._draw_com_marker(painter, lm, w, h)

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
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 0))
        for idx, lm in enumerate(landmarks):
            if lm.visibility <= 0.5:
                continue
            if idx not in _SKELETON_JOINT_INDICES:
                continue
            x = int(lm.x * w)
            y = int(lm.y * h)
            painter.drawEllipse(x - 3, y - 3, 6, 6)

    def _draw_angle_arcs(self, painter: QPainter, landmarks, w: int, h: int,
                         pose_result) -> None:
        """Draw angle arcs and numeric labels at elbow and wrist joints."""
        font = QFont("Monospace", 8)
        font.setStyleHint(QFont.TypeWriter)
        font.setBold(True)

        for vertex_idx, arm_a_idx, arm_b_idx, field, color in _ANGLE_JOINTS:
            angle_deg = getattr(pose_result, field, None)
            if angle_deg is None:
                continue

            # All three landmarks must be visible
            if (vertex_idx >= len(landmarks) or arm_a_idx >= len(landmarks)
                    or arm_b_idx >= len(landmarks)):
                continue
            v = landmarks[vertex_idx]
            a = landmarks[arm_a_idx]
            b = landmarks[arm_b_idx]
            if v.visibility <= 0.5 or a.visibility <= 0.5 or b.visibility <= 0.5:
                continue

            vx, vy = v.x * w, v.y * h
            ax, ay = a.x * w, a.y * h
            bx, by = b.x * w, b.y * h

            # Compute start angle and span for the arc
            angle_a = math.degrees(math.atan2(-(ay - vy), ax - vx))
            angle_b = math.degrees(math.atan2(-(by - vy), bx - vx))

            # Ensure we draw the smaller arc
            span = angle_b - angle_a
            while span > 180:
                span -= 360
            while span < -180:
                span += 360

            # Draw the arc
            pen = QPen(color, 2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            rect = QRectF(vx - _ARC_RADIUS, vy - _ARC_RADIUS,
                          _ARC_RADIUS * 2, _ARC_RADIUS * 2)
            # Qt draws arcs in 1/16th degree units, counter-clockwise
            painter.drawArc(rect, int(angle_a * 16), int(span * 16))

            # Draw numeric label offset from the joint
            label = f"{angle_deg:.0f}\u00b0"
            painter.setFont(font)
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(label)
            th = fm.height()

            # Position label along the bisector of the arc
            bisect_angle = math.radians(angle_a + span / 2)
            label_dist = _ARC_RADIUS + 10
            lx = vx + label_dist * math.cos(bisect_angle) - tw / 2
            ly = vy - label_dist * math.sin(bisect_angle) + th / 4

            # Background pill for readability
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 180))
            painter.drawRoundedRect(QRectF(lx - 2, ly - th + 2, tw + 4, th), 3, 3)

            painter.setPen(color)
            painter.drawText(QPointF(lx, ly), label)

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
