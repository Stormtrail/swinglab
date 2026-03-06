"""Camera / Pose tab widget with skeleton overlay, angle readouts, and drawing tools."""

from __future__ import annotations

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QMenu, QAction, QPushButton
from PyQt5.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QFont
from PyQt5.QtCore import Qt, QPointF, pyqtSignal

from wbb_golf.camera.com_estimator import SEGMENTS, _get_point
from .video_canvas import VideoCanvas
from .drawing_toolbar import DrawingToolbar

# Skeleton connections: pairs of MediaPipe landmark indices
_CONNECTIONS = [
    # Shoulders
    (11, 12),
    # Left arm
    (11, 13), (13, 15),
    # Right arm
    (12, 14), (14, 16),
    # Left torso
    (11, 23),
    # Right torso
    (12, 24),
    # Hips
    (23, 24),
    # Left leg
    (23, 25), (25, 27),
    # Right leg
    (24, 26), (26, 28),
    # Left foot
    (27, 31),
    # Right foot
    (28, 32),
]


class CameraTabWidget(QWidget):
    """Displays the camera feed with skeleton overlay, angle text, and drawing tools."""

    remove_requested = pyqtSignal(str)   # camera_id
    pose_toggle_requested = pyqtSignal(str)  # camera_id
    settings_requested = pyqtSignal(str)  # camera_id

    def __init__(self, camera_id: str = "", parent=None) -> None:
        super().__init__(parent)
        self._camera_id = camera_id
        self._skeleton_visible = True
        self._com_visible = True
        self._angles_visible = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._toolbar = DrawingToolbar()
        layout.addWidget(self._toolbar)

        self._canvas = VideoCanvas()
        layout.addWidget(self._canvas, stretch=1)

        # Settings button at right end of toolbar
        self._settings_btn = QPushButton("Settings")
        self._settings_btn.setCursor(Qt.PointingHandCursor)
        self._settings_btn.setStyleSheet(
            "QPushButton {"
            "  padding: 2px 6px; font-size: 10px; border: none;"
            "  background: transparent; color: #aaa; border-radius: 3px;"
            "}"
            "QPushButton:hover { background: #3a3a5c; color: white; }"
        )
        self._settings_btn.clicked.connect(
            lambda: self.settings_requested.emit(self._camera_id)
        )
        self._toolbar.layout().addWidget(self._settings_btn)

        # Wire toolbar signals to canvas
        self._toolbar.tool_changed.connect(self._canvas.set_tool)
        self._toolbar.color_changed.connect(self._canvas.set_color)
        self._toolbar.undo_clicked.connect(self._on_undo)
        self._toolbar.clear_clicked.connect(self._on_clear)

    @property
    def camera_id(self) -> str:
        return self._camera_id

    def update_frame(self, pose_frame, pose_result=None) -> None:
        """Draw camera frame with skeleton and angle overlay on full-res pixmap."""
        if not self.isVisible():
            return

        img = pose_frame.image
        h, w = img.shape[:2]

        # BGR -> RGB -> QImage -> QPixmap (full resolution)
        qimg = QImage(img.data, w, h, 3 * w, QImage.Format_RGB888).rgbSwapped()
        pixmap = QPixmap.fromImage(qimg)

        any_overlay = self._skeleton_visible or self._com_visible or self._angles_visible
        if pose_frame.landmarks and any_overlay:
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)

            if self._skeleton_visible:
                # Draw connections
                pen = QPen(QColor(0, 255, 128), 2)
                painter.setPen(pen)
                for i, j in _CONNECTIONS:
                    if i < len(pose_frame.landmarks) and j < len(pose_frame.landmarks):
                        a = pose_frame.landmarks[i]
                        b = pose_frame.landmarks[j]
                        if a.visibility > 0.5 and b.visibility > 0.5:
                            ax = int(a.x * w)
                            ay = int(a.y * h)
                            bx = int(b.x * w)
                            by = int(b.y * h)
                            painter.drawLine(ax, ay, bx, by)

                # Draw landmark dots
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 255, 0))
                for lm in pose_frame.landmarks:
                    if lm.visibility > 0.5:
                        x = int(lm.x * w)
                        y = int(lm.y * h)
                        painter.drawEllipse(x - 3, y - 3, 6, 6)

            if self._com_visible:
                self._draw_com_marker(painter, pose_frame.landmarks, w, h)

            if self._angles_visible and pose_result and pose_result.has_landmarks:
                self._draw_angles(painter, pose_result)

            painter.end()

        self._canvas.set_pixmap(pixmap)

    def show_playback_frame(self, frame_bgr) -> None:
        """Display a raw BGR frame during video playback (no pose overlay)."""
        if not self.isVisible():
            return
        h, w = frame_bgr.shape[:2]
        qimg = QImage(frame_bgr.data, w, h, 3 * w, QImage.Format_RGB888).rgbSwapped()
        pixmap = QPixmap.fromImage(qimg)
        self._canvas.set_pixmap(pixmap)

    def clear_data(self) -> None:
        """Reset to placeholder state."""
        self._canvas.set_pixmap(None)
        self._canvas.annotation_store.clear()
        self._canvas.update()

    def show_no_camera(self) -> None:
        """Show message when camera dependencies are missing."""
        self._canvas.set_pixmap(None)
        self._canvas.update()

    # -- overlay visibility setters -------------------------------------------

    def set_skeleton_visible(self, visible: bool) -> None:
        self._skeleton_visible = visible

    def set_com_visible(self, visible: bool) -> None:
        self._com_visible = visible

    def set_angles_visible(self, visible: bool) -> None:
        self._angles_visible = visible

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #2a2a4a; color: white; border: 1px solid #3a3a5c; }"
            "QMenu::item:selected { background: #4a4a6c; }"
        )

        all_visible = self._skeleton_visible and self._com_visible and self._angles_visible
        toggle_text = "Hide All Overlays" if all_visible else "Show All Overlays"
        toggle_action = menu.addAction(toggle_text)

        remove_action = None
        if self._camera_id:
            remove_action = menu.addAction("Remove Camera")

        action = menu.exec_(event.globalPos())
        if action == toggle_action:
            new_state = not all_visible
            self._skeleton_visible = new_state
            self._com_visible = new_state
            self._angles_visible = new_state
            self.pose_toggle_requested.emit(self._camera_id)
        elif action is not None and action == remove_action:
            self.remove_requested.emit(self._camera_id)

    def _on_undo(self) -> None:
        self._canvas.annotation_store.undo()
        self._canvas.update()

    def _on_clear(self) -> None:
        self._canvas.annotation_store.clear()
        self._canvas.update()

    def _draw_com_marker(self, painter: QPainter, landmarks, img_w, img_h) -> None:
        """Draw a magenta crosshair at the 2D projected CoM."""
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

        # Map normalised image coords to full-res pixel coords
        px = cx * img_w
        py = cy * img_h
        r = 8  # crosshair half-size

        pen = QPen(QColor(255, 0, 255), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        # Diamond shape
        painter.drawLine(QPointF(px - r, py), QPointF(px + r, py))
        painter.drawLine(QPointF(px, py - r), QPointF(px, py + r))
        painter.drawEllipse(QPointF(px, py), r, r)

        # Label
        font = QFont("Monospace", 8)
        font.setStyleHint(QFont.TypeWriter)
        painter.setFont(font)
        painter.drawText(int(px + r + 3), int(py - 2), "CoM")

    def _draw_angles(self, painter: QPainter, result) -> None:
        """Draw semi-transparent angle overlay in top-left corner."""
        lines = [
            f"Hip Rot:      {result.hip_rotation_deg:+6.1f}\u00b0",
            f"Shoulder Rot: {result.shoulder_rotation_deg:+6.1f}\u00b0",
            f"X-Factor:     {result.x_factor_deg:+6.1f}\u00b0",
            f"Spine Angle:  {result.spine_angle_deg:5.1f}\u00b0",
        ]
        if result.com_sway_mm is not None:
            lines.append(f"CoM Sway:     {result.com_sway_mm:+6.1f} mm")

        font = QFont("Monospace", 10)
        font.setStyleHint(QFont.TypeWriter)
        painter.setFont(font)

        # Background box
        fm = painter.fontMetrics()
        text_width = max(fm.horizontalAdvance(line) for line in lines)
        line_height = fm.height()
        box_w = text_width + 16
        box_h = line_height * len(lines) + 12
        margin = 8

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 160))
        painter.drawRoundedRect(margin, margin, box_w, box_h, 4, 4)

        # Text
        painter.setPen(QColor(255, 255, 0))
        y = margin + 6 + fm.ascent()
        for line in lines:
            painter.drawText(margin + 8, y, line)
            y += line_height
