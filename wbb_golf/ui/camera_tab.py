"""Camera / Pose tab widget with skeleton overlay, angle readouts, and drawing tools."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QMenu, QPushButton, QDialog
from PySide6.QtGui import QAction, QImage, QPixmap, QPainter, QPen, QColor, QFont
from PySide6.QtCore import Qt, QPointF, Signal

from wbb_golf.camera.capture import CaptureStats
from wbb_golf.camera.com_estimator import SEGMENTS, _get_point
from wbb_golf.camera.annotations import ClubHeadTrailStore
from wbb_golf.camera.image_stabilizer import ImageStabilizer, StabilizationAnchor
from .video_canvas import VideoCanvas
from .drawing_toolbar import DrawingToolbar
from . import theme

if TYPE_CHECKING:
    from wbb_golf.camera.spatial_calibration import SpatialCalibration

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


# Maps METRIC_REGISTRY keys for Camera/Pose metrics to GolfPoseResult attributes.
# Kept here because this is a UI-layer concern — the pose model has no registry dep.
# If a new Camera/Pose metric is added to METRIC_REGISTRY, add its attribute name here.
# test_pose_metric_attr_map_covers_all_camera_pose_registry_keys enforces this.
_POSE_METRIC_ATTR = {
    "hip_rotation": "hip_rotation_deg",
    "shoulder_rotation": "shoulder_rotation_deg",
    "x_factor": "x_factor_deg",
    "spine_angle": "spine_angle_deg",
    "torso_forward_bend": "torso_forward_bend_deg",
    "torso_side_bend": "torso_side_bend_deg",
    "pelvis_forward_bend": "pelvis_forward_bend_deg",
    "pelvis_side_bend": "pelvis_side_bend_deg",
    "com_sway": "com_sway_mm",
    "left_elbow": "left_elbow_angle_deg",
    "right_elbow": "right_elbow_angle_deg",
    "left_wrist": "left_wrist_angle_deg",
    "right_wrist": "right_wrist_angle_deg",
    "left_knee_flex": "left_knee_flex_deg",
    "right_knee_flex": "right_knee_flex_deg",
    "hip_hinge": "hip_hinge_deg",
    "left_arm_torso": "left_arm_torso_angle_deg",
    "right_arm_torso": "right_arm_torso_angle_deg",
    "spine_vs_vertical": "spine_angle_vs_vertical_deg",
}


def _pose_metric_value(result, metric_key: str) -> float | None:
    """Return the value for a registry key from a GolfPoseResult, or None.

    Handles unknown keys and missing attributes gracefully — both return None.
    """
    attr = _POSE_METRIC_ATTR.get(metric_key)
    if attr is None:
        return None
    return getattr(result, attr, None)


class CameraTabWidget(QWidget):
    """Displays the camera feed with skeleton overlay, angle text, and drawing tools."""

    remove_requested = Signal(str)   # camera_id
    pose_toggle_requested = Signal(str)  # camera_id
    settings_requested = Signal(str)  # camera_id
    calibration_changed = Signal(str)  # camera_id — emitted when spatial cal set/cleared

    def __init__(self, camera_id: str = "", parent=None) -> None:
        super().__init__(parent)
        self._camera_id = camera_id
        self._skeleton_visible = True
        self._com_visible = True
        self._angles_visible = True
        self._trail_visible = False
        self._trail_store = ClubHeadTrailStore()
        self._capture_stats: CaptureStats | None = None
        self._last_pixmap: QPixmap | None = None  # frozen frame for calibration dialog
        self._frame_width: int = 640
        self._frame_height: int = 480
        self._stabilizer: ImageStabilizer | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._toolbar = DrawingToolbar()
        layout.addWidget(self._toolbar)

        self._canvas = VideoCanvas()
        layout.addWidget(self._canvas, stretch=1)

        # Stabilize toggle button (right-click for anchor selection)
        self._stab_btn = QPushButton("Stabilize")
        self._stab_btn.setToolTip("Lock view to tracked body point (right-click for anchor)")
        self._stab_btn.setCheckable(True)
        self._stab_btn.setCursor(Qt.PointingHandCursor)
        self._stab_btn.toggled.connect(self._on_stabilize_toggled)
        self._stab_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self._stab_btn.customContextMenuRequested.connect(self._on_stab_context)
        self._toolbar.layout().addWidget(self._stab_btn)

        # Scale calibration button
        self._scale_btn = QPushButton("Scale")
        self._scale_btn.setToolTip("Spatial calibration — set reference distance")
        self._scale_btn.setCursor(Qt.PointingHandCursor)
        self._scale_btn.clicked.connect(self._on_scale_clicked)
        self._toolbar.layout().addWidget(self._scale_btn)

        # Settings button at right end of toolbar
        self._settings_btn = QPushButton("Settings")
        self._settings_btn.setCursor(Qt.PointingHandCursor)
        self._settings_btn.clicked.connect(
            lambda: self.settings_requested.emit(self._camera_id)
        )
        self._toolbar.layout().addWidget(self._settings_btn)

        # Wire toolbar signals to canvas
        self._toolbar.tool_changed.connect(self._canvas.set_tool)
        self._toolbar.color_changed.connect(self._canvas.set_color)
        self._toolbar.undo_clicked.connect(self._on_undo)
        self._toolbar.clear_clicked.connect(self._on_clear)
        self._toolbar.trail_toggled.connect(self._on_trail_toggled)
        self._toolbar.clear_trail_clicked.connect(self._on_clear_trail)

        # Per-camera overlay toggles
        self._toolbar.skeleton_toggled.connect(self._on_skeleton_btn_toggled)
        self._toolbar.com_toggled.connect(self._on_com_btn_toggled)
        self._toolbar.angles_toggled.connect(self._on_angles_btn_toggled)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

        # Cache the configurable pose overlay metric keys. Read once at
        # construction to avoid reading settings.json on every paint.
        # Settings changes take effect on app restart or via
        # refresh_overlay_config() called externally.
        from .settings_config import load_settings
        self._overlay_keys: list[str] = list(
            load_settings().get("overlay_pose_metrics", [])
        )

    def refresh_overlay_config(self) -> None:
        """Re-read the overlay metric key list from settings.

        Call this after the user changes overlay settings so the new
        list takes effect without restarting the app.
        """
        from .settings_config import load_settings
        self._overlay_keys = list(
            load_settings().get("overlay_pose_metrics", [])
        )
        self.update()

    @property
    def camera_id(self) -> str:
        return self._camera_id

    @property
    def spatial_calibration(self) -> SpatialCalibration | None:
        return self._canvas.spatial_calibration

    def set_spatial_calibration(self, cal: SpatialCalibration | None) -> None:
        """Apply a spatial calibration (or clear it)."""
        self._canvas.set_spatial_calibration(cal)
        self._update_scale_btn_style()

    def update_frame(self, pose_frame, pose_result=None) -> None:
        """Draw camera frame with skeleton and angle overlay on full-res pixmap."""
        if not self.isVisible():
            return

        img = np.ascontiguousarray(pose_frame.image)
        h, w = img.shape[:2]
        self._frame_width = w
        self._frame_height = h

        # Create QImage that owns its own buffer, then copy pixels into it.
        # Avoids PySide6 memoryview issues on Windows/PyInstaller builds.
        rgb = img[:, :, ::-1].copy()  # BGR→RGB, new contiguous array
        qimg = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(qimg)
        self._last_pixmap = pixmap

        # Accumulate trail BEFORE painting so current frame is included
        if self._trail_visible and pose_frame.landmarks:
            self._trail_store.push_from_landmarks(pose_frame.landmarks)

        any_overlay = self._skeleton_visible or self._com_visible or self._angles_visible
        has_trail = self._trail_visible and self._trail_store.point_count > 0
        has_stats = self._capture_stats is not None
        needs_painter = (pose_frame.landmarks and any_overlay) or has_trail or has_stats

        if needs_painter:
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)

            if pose_frame.landmarks and any_overlay:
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

            if has_trail:
                self._draw_trail(painter, w, h)

            if has_stats:
                self._draw_health_overlay(painter, w, h)

            painter.end()

        # Apply stabilization offset before handing pixmap to canvas
        if self._stabilizer is not None and pose_frame.landmarks:
            dx, dy = self._stabilizer.update(pose_frame.landmarks)
            self._canvas.set_stabilization_offset(dx, dy)
        else:
            if self._stabilizer is not None:
                dx, dy = self._stabilizer.update(None)
                self._canvas.set_stabilization_offset(dx, dy)
            else:
                self._canvas.set_stabilization_offset(0.0, 0.0)

        self._canvas.set_pixmap(pixmap)

    def show_playback_frame(self, frame_bgr, landmarks=None) -> None:
        """Display a raw BGR frame during video playback with optional trail overlay."""
        if not self.isVisible():
            return
        frame_bgr = np.ascontiguousarray(frame_bgr)
        h, w = frame_bgr.shape[:2]
        # Use BGR888 directly to avoid an expensive BGR→RGB copy per frame
        qimg = QImage(frame_bgr.data, w, h, 3 * w, QImage.Format_BGR888).copy()
        pixmap = QPixmap.fromImage(qimg)

        if self._trail_visible and landmarks:
            self._trail_store.push_from_landmarks(landmarks)

        if self._trail_visible and self._trail_store.point_count > 0:
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            self._draw_trail(painter, w, h)
            painter.end()

        # Stabilization during playback
        if self._stabilizer is not None:
            dx, dy = self._stabilizer.update(landmarks)
            self._canvas.set_stabilization_offset(dx, dy)
        else:
            self._canvas.set_stabilization_offset(0.0, 0.0)

        self._canvas.set_pixmap(pixmap)

    def clear_data(self) -> None:
        """Reset to placeholder state."""
        if self._stabilizer is not None:
            self._stabilizer.reset()
        self._canvas.set_stabilization_offset(0.0, 0.0)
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
        self._toolbar.set_overlay_states(
            self._skeleton_visible, self._com_visible,
            self._angles_visible, self._trail_visible,
        )

    def set_com_visible(self, visible: bool) -> None:
        self._com_visible = visible
        self._toolbar.set_overlay_states(
            self._skeleton_visible, self._com_visible,
            self._angles_visible, self._trail_visible,
        )

    def set_angles_visible(self, visible: bool) -> None:
        self._angles_visible = visible
        self._toolbar.set_overlay_states(
            self._skeleton_visible, self._com_visible,
            self._angles_visible, self._trail_visible,
        )

    def set_trail_visible(self, visible: bool) -> None:
        self._trail_visible = visible
        self._toolbar.set_overlay_states(
            self._skeleton_visible, self._com_visible,
            self._angles_visible, self._trail_visible,
        )

    def update_stats(self, stats: CaptureStats) -> None:
        """Update capture health stats (called ~1/s from CameraManager)."""
        self._capture_stats = stats

    # -- per-camera overlay button handlers -----------------------------------

    def _on_skeleton_btn_toggled(self, checked: bool) -> None:
        self._skeleton_visible = checked

    def _on_com_btn_toggled(self, checked: bool) -> None:
        self._com_visible = checked

    def _on_angles_btn_toggled(self, checked: bool) -> None:
        self._angles_visible = checked

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self._settings_btn.setStyleSheet(
            f"QPushButton {{"
            f"  padding: 2px 6px; font-size: 10px; border: none;"
            f"  background: transparent; color: {t['text_secondary']}; border-radius: 3px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
        )
        self._update_stab_btn_style()
        self._update_scale_btn_style()

    def contextMenuEvent(self, event) -> None:
        t = theme.current_theme()
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; }}"
            f"QMenu::item:selected {{ background: {t['button_active']}; }}"
        )

        all_visible = self._skeleton_visible and self._com_visible and self._angles_visible
        toggle_text = "Hide All Overlays" if all_visible else "Show All Overlays"
        toggle_action = menu.addAction(toggle_text)

        remove_action = None
        if self._camera_id:
            remove_action = menu.addAction("Remove Camera")

        action = menu.exec(event.globalPos())
        if action == toggle_action:
            new_state = not all_visible
            self._skeleton_visible = new_state
            self._com_visible = new_state
            self._angles_visible = new_state
            self.pose_toggle_requested.emit(self._camera_id)
        elif action is not None and action == remove_action:
            self.remove_requested.emit(self._camera_id)

    def _on_trail_toggled(self, checked: bool) -> None:
        self._trail_visible = checked

    def _on_clear_trail(self) -> None:
        self._trail_store.clear()

    def _on_stabilize_toggled(self, checked: bool) -> None:
        """Toggle image stabilization on/off."""
        if checked:
            self._stabilizer = ImageStabilizer(StabilizationAnchor.MID_HIP)
        else:
            self._stabilizer = None
            self._canvas.set_stabilization_offset(0.0, 0.0)
        self._update_stab_btn_style()

    def _on_stab_context(self, pos) -> None:
        """Show anchor selection menu on right-click."""
        t = theme.current_theme()
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; }}"
            f"QMenu::item:selected {{ background: {t['button_active']}; }}"
        )
        current_anchor = self._stabilizer.anchor if self._stabilizer else None
        for anchor in StabilizationAnchor:
            label = anchor.value.replace("_", " ").title()
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(anchor == current_anchor)
            action.setData(anchor)

        chosen = menu.exec(self._stab_btn.mapToGlobal(pos))
        if chosen is not None:
            anchor = chosen.data()
            self._stabilizer = ImageStabilizer(anchor)
            self._stab_btn.setChecked(True)
            self._update_stab_btn_style()

    def _update_stab_btn_style(self) -> None:
        """Highlight the Stabilize button when active."""
        t = theme.current_theme()
        if self._stabilizer is not None:
            self._stab_btn.setStyleSheet(
                f"QPushButton {{"
                f"  padding: 2px 6px; font-size: 10px; border: none;"
                f"  background: {t['button_active']}; color: #00e5ff;"
                f"  border-radius: 3px; font-weight: bold;"
                f"}}"
            )
        else:
            self._stab_btn.setStyleSheet(
                f"QPushButton {{"
                f"  padding: 2px 6px; font-size: 10px; border: none;"
                f"  background: transparent; color: {t['text_secondary']};"
                f"  border-radius: 3px;"
                f"}}"
                f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
            )

    def _on_scale_clicked(self) -> None:
        """Open spatial calibration dialog on a frozen video frame."""
        if self._last_pixmap is None:
            return
        from .spatial_calibration_dialog import SpatialCalibrationDialog

        existing = self._canvas.spatial_calibration
        dlg = SpatialCalibrationDialog(
            self._last_pixmap,
            self._frame_width, self._frame_height,
            existing=existing,
            parent=self,
        )
        if dlg.exec() == QDialog.Accepted:
            cal = dlg.calibration()
            self._canvas.set_spatial_calibration(cal)
            self._update_scale_btn_style()
            self.calibration_changed.emit(self._camera_id)

    def _update_scale_btn_style(self) -> None:
        """Highlight the Scale button when calibration is active."""
        t = theme.current_theme()
        if self._canvas.spatial_calibration is not None:
            self._scale_btn.setStyleSheet(
                f"QPushButton {{"
                f"  padding: 2px 6px; font-size: 10px; border: none;"
                f"  background: {t['button_active']}; color: #00ff88;"
                f"  border-radius: 3px; font-weight: bold;"
                f"}}"
            )
        else:
            self._scale_btn.setStyleSheet(
                f"QPushButton {{"
                f"  padding: 2px 6px; font-size: 10px; border: none;"
                f"  background: transparent; color: {t['text_secondary']};"
                f"  border-radius: 3px;"
                f"}}"
                f"QPushButton:hover {{ background: {t['button_bg']}; color: {t['text']}; }}"
            )

    def _on_undo(self) -> None:
        self._canvas.annotation_store.undo()
        self._canvas.update()

    def _on_clear(self) -> None:
        self._canvas.annotation_store.clear()
        self._canvas.update()

    def _draw_trail(self, painter: QPainter, img_w: int, img_h: int) -> None:
        """Draw left (cyan) and right (orange) club head trail with alpha decay."""
        for trail, color in [
            (self._trail_store.left_trail, QColor(0, 255, 255)),
            (self._trail_store.right_trail, QColor(255, 165, 0)),
        ]:
            n = len(trail)
            if n < 1:
                continue
            # Draw segments with alpha fading: oldest = ~10% opacity, newest = 100%
            if n >= 2:
                for k in range(n - 1):
                    # alpha ramps from 25 (oldest) to 255 (newest)
                    alpha = int(25 + (230 * (k + 1)) / n)
                    seg_color = QColor(color.red(), color.green(), color.blue(), alpha)
                    pen = QPen(seg_color, 2)
                    painter.setPen(pen)
                    painter.setBrush(Qt.NoBrush)
                    x0 = int(trail[k][0] * img_w)
                    y0 = int(trail[k][1] * img_h)
                    x1 = int(trail[k + 1][0] * img_w)
                    y1 = int(trail[k + 1][1] * img_h)
                    painter.drawLine(x0, y0, x1, y1)
            # Solid dot at latest position
            last = trail[-1]
            lx = int(last[0] * img_w)
            ly = int(last[1] * img_h)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(lx - 4, ly - 4, 8, 8)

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
        """Draw a configurable set of pose metrics in the top-left corner.

        The metric keys displayed are controlled by
        AppSettings.overlay_pose_metrics, cached on the widget at
        construction and refreshed via refresh_overlay_config().
        """
        from .metric_registry import METRIC_REGISTRY

        keys = self._overlay_keys
        if not keys:
            return

        lines = []
        for key in keys:
            md = METRIC_REGISTRY.get(key)
            if md is None:
                continue  # typo / removed / future metric — silently skip
            value = _pose_metric_value(result, key)
            if value is None:
                continue  # not available this frame
            label = md.label
            formatted = md.format_fn(value)
            lines.append(f"{label:<16} {formatted:>10}")

        if not lines:
            return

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

    def _draw_health_overlay(self, painter: QPainter, img_w: int, img_h: int) -> None:
        """Draw capture health stats (FPS, drops, load %) in top-right corner."""
        stats = self._capture_stats
        if stats is None:
            return

        # Color-code by health: green = good, yellow = warning, red = bad
        def _fps_color(fps: float) -> QColor:
            if fps >= 25:
                return QColor(0, 255, 128)
            if fps >= 15:
                return QColor(255, 200, 0)
            return QColor(255, 60, 60)

        def _load_color(load: float) -> QColor:
            if load <= 70:
                return QColor(0, 255, 128)
            if load <= 90:
                return QColor(255, 200, 0)
            return QColor(255, 60, 60)

        def _drop_color(drops: int) -> QColor:
            if drops == 0:
                return QColor(0, 255, 128)
            if drops < 10:
                return QColor(255, 200, 0)
            return QColor(255, 60, 60)

        lines = [
            (f"FPS: {stats.measured_fps:.1f}", _fps_color(stats.measured_fps)),
            (f"Load: {stats.load_pct:.0f}%", _load_color(stats.load_pct)),
            (f"Drops: {stats.drop_count}", _drop_color(stats.drop_count)),
        ]

        font = QFont("Monospace", 9)
        font.setStyleHint(QFont.TypeWriter)
        painter.setFont(font)

        fm = painter.fontMetrics()
        text_width = max(fm.horizontalAdvance(t) for t, _ in lines)
        line_height = fm.height()
        box_w = text_width + 16
        box_h = line_height * len(lines) + 12
        margin = 8

        box_x = img_w - box_w - margin
        box_y = margin

        # Semi-transparent background
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 160))
        painter.drawRoundedRect(box_x, box_y, box_w, box_h, 4, 4)

        # Draw each line with its health color
        y = box_y + 6 + fm.ascent()
        for text, color in lines:
            painter.setPen(color)
            painter.drawText(box_x + 8, y, text)
            y += line_height
