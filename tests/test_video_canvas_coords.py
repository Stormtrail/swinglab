"""Tests for video canvas coordinate mapping math (pure function, no Qt)."""

from wbb_golf.ui.video_canvas import compute_video_rect


class TestComputeVideoRect:
    def test_exact_fit(self):
        """Widget exactly matches pixmap aspect ratio — no letterbox."""
        x, y, w, h = compute_video_rect(640, 480, 640, 480)
        assert (x, y) == (0, 0)
        assert (w, h) == (640, 480)

    def test_wider_widget(self):
        """Widget is wider than pixmap — side bars (pillarbox)."""
        x, y, w, h = compute_video_rect(640, 480, 1280, 480)
        # Scale limited by height: scale = 480/480 = 1.0
        assert w == 640
        assert h == 480
        # Centered horizontally
        assert x == (1280 - 640) // 2
        assert y == 0

    def test_taller_widget(self):
        """Widget is taller than pixmap — top/bottom bars (letterbox)."""
        x, y, w, h = compute_video_rect(640, 480, 640, 960)
        # Scale limited by width: scale = 640/640 = 1.0
        assert w == 640
        assert h == 480
        assert x == 0
        assert y == (960 - 480) // 2

    def test_scaled_down(self):
        """Pixmap larger than widget — scales down proportionally."""
        x, y, w, h = compute_video_rect(1280, 720, 640, 360)
        # scale = min(640/1280, 360/720) = 0.5
        assert w == 640
        assert h == 360
        assert x == 0
        assert y == 0

    def test_scaled_down_with_letterbox(self):
        """Pixmap is 16:9, widget is 4:3 — letterbox."""
        x, y, w, h = compute_video_rect(1600, 900, 800, 600)
        # scale = min(800/1600, 600/900) = min(0.5, 0.667) = 0.5
        assert w == 800
        assert h == 450
        assert x == 0
        assert y == (600 - 450) // 2

    def test_zero_pixmap(self):
        """Zero-size pixmap returns empty rect."""
        assert compute_video_rect(0, 0, 640, 480) == (0, 0, 0, 0)

    def test_zero_widget(self):
        """Zero-size widget returns empty rect."""
        assert compute_video_rect(640, 480, 0, 0) == (0, 0, 0, 0)

    def test_negative_dimensions(self):
        """Negative dimensions treated as invalid."""
        assert compute_video_rect(-1, 480, 640, 480) == (0, 0, 0, 0)

    def test_round_trip_center(self):
        """Normalized center (0.5, 0.5) maps to center of video rect."""
        x, y, w, h = compute_video_rect(640, 480, 1280, 960)
        # norm (0.5, 0.5) -> widget pixel
        widget_x = x + 0.5 * w
        widget_y = y + 0.5 * h
        # widget pixel -> norm
        nx = (widget_x - x) / w
        ny = (widget_y - y) / h
        assert abs(nx - 0.5) < 1e-9
        assert abs(ny - 0.5) < 1e-9

    def test_round_trip_corner(self):
        """Normalized origin (0, 0) round-trips correctly."""
        x, y, w, h = compute_video_rect(640, 480, 800, 600)
        widget_x = x + 0.0 * w
        widget_y = y + 0.0 * h
        nx = (widget_x - x) / w
        ny = (widget_y - y) / h
        assert abs(nx) < 1e-9
        assert abs(ny) < 1e-9
