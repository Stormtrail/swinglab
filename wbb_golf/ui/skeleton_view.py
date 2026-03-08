"""Skeleton-only view: stick figure on a dark background (no camera feed)."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QPen, QColor, QFont
from PySide6.QtCore import Qt, QPointF

from wbb_golf.camera.com_estimator import SEGMENTS, _get_point
from .camera_tab import _CONNECTIONS


class SkeletonView(QWidget):
    """Draws the MediaPipe skeleton on a plain dark background."""

    _BG_COLOR = QColor(30, 30, 30)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._landmarks = None
        self._skeleton_visible = True
        self._com_visible = True

    # -- public API ----------------------------------------------------------

    def update_pose(self, landmarks, pose_result=None) -> None:
        """Store latest landmarks and schedule a repaint."""
        self._landmarks = landmarks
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
        for lm in landmarks:
            if lm.visibility > 0.5:
                x = int(lm.x * w)
                y = int(lm.y * h)
                painter.drawEllipse(x - 3, y - 3, 6, 6)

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
