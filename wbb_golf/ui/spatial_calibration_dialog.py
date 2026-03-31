"""Spatial calibration dialog — mark a reference distance on a video frame."""

from __future__ import annotations

import math

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QDoubleSpinBox, QDialogButtonBox, QWidget, QComboBox,
)
from PySide6.QtGui import QPainter, QPen, QColor, QPixmap, QFont
from PySide6.QtCore import Qt, QPointF, Signal

from wbb_golf.camera.spatial_calibration import SpatialCalibration
from wbb_golf.ui.video_canvas import compute_video_rect
from wbb_golf.ui import theme


class _CalibrationCanvas(QWidget):
    """Mini canvas that lets the user click two points on a frozen frame."""

    point_placed = Signal()  # emitted when a new point is placed

    def __init__(self, pixmap: QPixmap, parent=None) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._points: list[tuple[float, float]] = []  # normalised (0-1)
        self.setMinimumSize(320, 240)
        self.setCursor(Qt.CrossCursor)

    @property
    def points(self) -> list[tuple[float, float]]:
        return list(self._points)

    def reset_points(self) -> None:
        self._points.clear()
        self.update()

    # -- coordinate helpers -----------------------------------------------

    def _video_rect(self) -> tuple[int, int, int, int]:
        return compute_video_rect(
            self._pixmap.width(), self._pixmap.height(),
            self.width(), self.height(),
        )

    def _widget_to_norm(self, pos) -> tuple[float, float] | None:
        rx, ry, rw, rh = self._video_rect()
        if rw <= 0 or rh <= 0:
            return None
        nx = max(0.0, min(1.0, (pos.x() - rx) / rw))
        ny = max(0.0, min(1.0, (pos.y() - ry) / rh))
        return (nx, ny)

    def _norm_to_widget(self, pt: tuple[float, float]) -> QPointF:
        rx, ry, rw, rh = self._video_rect()
        return QPointF(rx + pt[0] * rw, ry + pt[1] * rh)

    # -- painting ---------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        t = theme.current_theme()
        painter.fillRect(self.rect(), QColor(t["canvas_bg"]))

        rx, ry, rw, rh = self._video_rect()
        if rw > 0 and rh > 0:
            painter.drawPixmap(rx, ry, rw, rh, self._pixmap)

        # Draw placed points and connecting line
        if len(self._points) >= 1:
            pen = QPen(QColor("#00ff88"), 2)
            painter.setPen(pen)
            p0 = self._norm_to_widget(self._points[0])
            self._draw_crosshair(painter, p0)

        if len(self._points) >= 2:
            p1 = self._norm_to_widget(self._points[1])
            self._draw_crosshair(painter, p1)
            # connecting line
            dash_pen = QPen(QColor("#00ff88"), 1, Qt.DashLine)
            painter.setPen(dash_pen)
            painter.drawLine(p0, p1)
            # pixel distance label at midpoint
            mid = QPointF((p0.x() + p1.x()) / 2, (p0.y() + p1.y()) / 2)
            dx = (self._points[1][0] - self._points[0][0]) * self._pixmap.width()
            dy = (self._points[1][1] - self._points[0][1]) * self._pixmap.height()
            px_dist = math.hypot(dx, dy)
            font = QFont("Monospace", 9)
            font.setStyleHint(QFont.TypeWriter)
            painter.setFont(font)
            painter.setPen(QColor("#00ff88"))
            painter.drawText(int(mid.x()) + 6, int(mid.y()) - 4,
                             f"{px_dist:.1f} px")

        painter.end()

    @staticmethod
    def _draw_crosshair(painter: QPainter, pt: QPointF) -> None:
        r = 6
        painter.drawLine(QPointF(pt.x() - r, pt.y()), QPointF(pt.x() + r, pt.y()))
        painter.drawLine(QPointF(pt.x(), pt.y() - r), QPointF(pt.x(), pt.y() + r))
        painter.drawEllipse(pt, r, r)

    # -- mouse interaction ------------------------------------------------

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        pt = self._widget_to_norm(event.pos())
        if pt is None:
            return
        if len(self._points) >= 2:
            # restart: clear and place first point
            self._points.clear()
        self._points.append(pt)
        self.update()
        self.point_placed.emit()


class SpatialCalibrationDialog(QDialog):
    """Dialog for setting up spatial calibration on a frozen video frame.

    The user clicks two endpoints of a known reference object and enters
    the real-world distance.  On *accept*, ``calibration()`` returns the
    resulting ``SpatialCalibration`` instance.
    """

    def __init__(self, pixmap: QPixmap, frame_width: int, frame_height: int,
                 existing: SpatialCalibration | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Spatial Calibration")
        self.setMinimumSize(560, 440)
        self._frame_width = frame_width
        self._frame_height = frame_height

        layout = QVBoxLayout(self)

        # Instructions
        self._instructions = QLabel(
            "Click two endpoints of a reference object with known length."
        )
        self._instructions.setWordWrap(True)
        layout.addWidget(self._instructions)

        # Canvas
        self._canvas = _CalibrationCanvas(pixmap)
        layout.addWidget(self._canvas, stretch=1)

        # Distance input row
        dist_row = QHBoxLayout()
        dist_row.addWidget(QLabel("Known distance:"))
        self._dist_spin = QDoubleSpinBox()
        self._dist_spin.setRange(0.1, 100_000.0)
        self._dist_spin.setDecimals(1)
        self._dist_spin.setSuffix(" mm")
        self._dist_spin.setValue(1000.0)  # default 1 m
        dist_row.addWidget(self._dist_spin)

        # Preset known objects
        self._preset_combo = QComboBox()
        self._preset_combo.addItem("Custom", None)
        self._preset_combo.addItem("Golf club (1067 mm / 42\")", 1067.0)
        self._preset_combo.addItem("Alignment stick (1219 mm / 48\")", 1219.0)
        self._preset_combo.addItem("Doorway width (914 mm / 36\")", 914.0)
        self._preset_combo.addItem("1 metre stick", 1000.0)
        self._preset_combo.currentIndexChanged.connect(self._on_preset)
        dist_row.addWidget(self._preset_combo)

        layout.addLayout(dist_row)

        # Result label
        self._result_label = QLabel("")
        layout.addWidget(self._result_label)

        # Buttons
        self._button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        self._button_box.button(QDialogButtonBox.Ok).setEnabled(False)
        self._button_box.accepted.connect(self.accept)
        self._button_box.rejected.connect(self.reject)
        layout.addWidget(self._button_box)

        # Wire up
        self._canvas.point_placed.connect(self._on_point_placed)
        self._dist_spin.valueChanged.connect(self._update_result)

        # Restore existing calibration
        if existing is not None:
            self._canvas._points = [existing.point_a, existing.point_b]
            self._dist_spin.setValue(existing.known_distance_mm)
            self._canvas.update()
            self._update_result()

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def _on_preset(self, index: int) -> None:
        val = self._preset_combo.itemData(index)
        if val is not None:
            self._dist_spin.setValue(val)

    def _on_point_placed(self) -> None:
        pts = self._canvas.points
        n = len(pts)
        if n == 1:
            self._instructions.setText("Now click the second endpoint.")
            self._button_box.button(QDialogButtonBox.Ok).setEnabled(False)
        elif n >= 2:
            self._instructions.setText(
                "Reference set. Adjust distance if needed, then click OK. "
                "Click the image to re-do."
            )
            self._button_box.button(QDialogButtonBox.Ok).setEnabled(True)
        self._update_result()

    def _update_result(self) -> None:
        pts = self._canvas.points
        if len(pts) < 2:
            self._result_label.setText("")
            return
        dx = (pts[1][0] - pts[0][0]) * self._frame_width
        dy = (pts[1][1] - pts[0][1]) * self._frame_height
        px_dist = math.hypot(dx, dy)
        known = self._dist_spin.value()
        if px_dist > 0:
            mm_per_px = known / px_dist
            self._result_label.setText(
                f"Scale: {mm_per_px:.3f} mm/pixel  "
                f"({px_dist:.1f} px = {known:.1f} mm)"
            )
        else:
            self._result_label.setText("Points too close together.")

    def calibration(self) -> SpatialCalibration | None:
        """Return the calibration, or ``None`` if incomplete."""
        pts = self._canvas.points
        if len(pts) < 2:
            return None
        return SpatialCalibration(
            point_a=pts[0],
            point_b=pts[1],
            known_distance_mm=self._dist_spin.value(),
            frame_width=self._frame_width,
            frame_height=self._frame_height,
        )

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
            f"QDoubleSpinBox {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"  padding: 4px 8px;"
            f"}}"
            f"QComboBox {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"  padding: 4px 8px;"
            f"}}"
            f"QComboBox::drop-down {{ border: none; }}"
            f"QComboBox QAbstractItemView {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  selection-background-color: {t['button_bg']};"
            f"}}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 6px 12px; border-radius: 4px; min-width: 70px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )
