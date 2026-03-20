"""Video canvas widget with annotation drawing overlay."""

from __future__ import annotations

import math

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QPen, QColor, QPixmap
from PySide6.QtCore import Qt, QPointF

from wbb_golf.camera.annotations import (
    Annotation, AnnotationStore, DrawTool, NormPoint,
)
from wbb_golf.ui import theme


def compute_video_rect(
    pixmap_w: int, pixmap_h: int, widget_w: int, widget_h: int,
) -> tuple[int, int, int, int]:
    """Compute the centered, aspect-preserved video rectangle.

    Returns (x, y, w, h) within the widget.
    """
    if pixmap_w <= 0 or pixmap_h <= 0 or widget_w <= 0 or widget_h <= 0:
        return (0, 0, 0, 0)

    scale = min(widget_w / pixmap_w, widget_h / pixmap_h)
    w = int(pixmap_w * scale)
    h = int(pixmap_h * scale)
    x = (widget_w - w) // 2
    y = (widget_h - h) // 2
    return (x, y, w, h)


class VideoCanvas(QWidget):
    """Displays a video frame with annotation overlays and mouse drawing."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._store = AnnotationStore()
        self._current_ann: Annotation | None = None  # in-progress annotation
        self._active_tool: DrawTool | None = None
        self._active_color: str = "#ff0000"
        self._pen_width: float = 2.0
        self.setMouseTracking(False)

    # --- Public API ---

    def set_pixmap(self, pixmap: QPixmap) -> None:
        """Set the current video frame and trigger repaint."""
        self._pixmap = pixmap
        self.update()

    def set_tool(self, tool: DrawTool | None) -> None:
        self._active_tool = tool

    def set_color(self, color: str) -> None:
        self._active_color = color

    @property
    def annotation_store(self) -> AnnotationStore:
        return self._store

    # --- Coordinate mapping ---

    def _video_rect(self) -> tuple[int, int, int, int]:
        if self._pixmap is None:
            return (0, 0, 0, 0)
        return compute_video_rect(
            self._pixmap.width(), self._pixmap.height(),
            self.width(), self.height(),
        )

    def _widget_to_norm(self, pos) -> NormPoint | None:
        """Convert widget pixel position to normalized (0-1) video coords."""
        rx, ry, rw, rh = self._video_rect()
        if rw <= 0 or rh <= 0:
            return None
        nx = max(0.0, min(1.0, (pos.x() - rx) / rw))
        ny = max(0.0, min(1.0, (pos.y() - ry) / rh))
        return (nx, ny)

    def _norm_to_widget(self, pt: NormPoint) -> QPointF:
        """Convert normalized (0-1) video coords to widget pixel position."""
        rx, ry, rw, rh = self._video_rect()
        return QPointF(rx + pt[0] * rw, ry + pt[1] * rh)

    # --- Paint ---

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Fill background
        t = theme.current_theme()
        painter.fillRect(self.rect(), QColor(t["canvas_bg"]))

        if self._pixmap is None:
            # Placeholder text
            painter.setPen(QColor(t["text_placeholder"]))
            painter.drawText(self.rect(), Qt.AlignCenter,
                             "Camera inactive \u2014 click Camera to start")
            painter.end()
            return

        # Draw the video frame centered and aspect-preserved.
        # Use drawPixmap with target rect instead of creating a scaled copy;
        # this avoids a per-frame QPixmap allocation and lets Qt's paint
        # engine handle the scaling (often hardware-accelerated).
        rx, ry, rw, rh = self._video_rect()
        if rw > 0 and rh > 0:
            painter.drawPixmap(rx, ry, rw, rh, self._pixmap)

        # Draw committed annotations
        for ann in self._store.annotations:
            self._paint_annotation(painter, ann)

        # Draw in-progress annotation
        if self._current_ann is not None:
            self._paint_annotation(painter, self._current_ann)

        painter.end()

    def _paint_annotation(self, painter: QPainter, ann: Annotation) -> None:
        """Render a single annotation using normalized coords."""
        _, _, rw, _ = self._video_rect()
        if rw <= 0 or len(ann.points) < 1:
            return

        scale_factor = rw / 640.0
        pen = QPen(QColor(ann.color), ann.width * scale_factor)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        if ann.tool == DrawTool.LINE and len(ann.points) >= 2:
            p0 = self._norm_to_widget(ann.points[0])
            p1 = self._norm_to_widget(ann.points[1])
            painter.drawLine(p0, p1)

        elif ann.tool == DrawTool.CIRCLE and len(ann.points) >= 2:
            center = self._norm_to_widget(ann.points[0])
            edge = self._norm_to_widget(ann.points[1])
            radius = math.hypot(edge.x() - center.x(), edge.y() - center.y())
            painter.drawEllipse(center, radius, radius)

        elif ann.tool == DrawTool.FREEHAND and len(ann.points) >= 2:
            for i in range(1, len(ann.points)):
                p0 = self._norm_to_widget(ann.points[i - 1])
                p1 = self._norm_to_widget(ann.points[i])
                painter.drawLine(p0, p1)

    # --- Mouse drawing ---

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self._active_tool is None:
            super().mousePressEvent(event)
            return

        pt = self._widget_to_norm(event.pos())
        if pt is None:
            return

        self._current_ann = Annotation(
            tool=self._active_tool,
            color=self._active_color,
            width=self._pen_width,
            points=[pt],
        )
        if self._active_tool in (DrawTool.LINE, DrawTool.CIRCLE):
            self._current_ann.points.append(pt)  # endpoint placeholder

    def mouseMoveEvent(self, event) -> None:
        if self._current_ann is None:
            return

        pt = self._widget_to_norm(event.pos())
        if pt is None:
            return

        if self._current_ann.tool in (DrawTool.LINE, DrawTool.CIRCLE):
            # Replace the endpoint
            if len(self._current_ann.points) >= 2:
                self._current_ann.points[1] = pt
        elif self._current_ann.tool == DrawTool.FREEHAND:
            self._current_ann.points.append(pt)

        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self._current_ann is None:
            super().mouseReleaseEvent(event)
            return

        # Only commit annotations with at least 2 points
        if len(self._current_ann.points) >= 2:
            self._store.add(self._current_ann)
        self._current_ann = None
        self.update()
