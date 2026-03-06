"""Transport bar for review mode: play/pause, step, slider, frame & time display."""

from __future__ import annotations

from PyQt5.QtWidgets import QWidget, QHBoxLayout, QPushButton, QSlider, QLabel
from PyQt5.QtCore import Qt, pyqtSignal

from . import theme


class TransportBar(QWidget):
    """36 px fixed-height dark-themed transport control bar."""

    play_pause_clicked = pyqtSignal()
    step_forward_clicked = pyqtSignal()
    step_backward_clicked = pyqtSignal()
    seek_requested = pyqtSignal(int)
    speed_changed = pyqtSignal(float)
    exit_review_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(4)

        # Exit review
        self._exit_btn = QPushButton("X Exit")
        self._exit_btn.setToolTip("Exit review mode")
        self._exit_btn.clicked.connect(self.exit_review_clicked)
        layout.addWidget(self._exit_btn)

        # Separator
        sep = QLabel("|")
        layout.addWidget(sep)

        # Step backward
        self._back_btn = QPushButton("|<")
        self._back_btn.setToolTip("Step backward (Left arrow)")
        self._back_btn.clicked.connect(self.step_backward_clicked)
        layout.addWidget(self._back_btn)

        # Play / Pause
        self._play_btn = QPushButton("Play")
        self._play_btn.setToolTip("Play / Pause (Space)")
        self._play_btn.clicked.connect(self.play_pause_clicked)
        layout.addWidget(self._play_btn)

        # Step forward
        self._fwd_btn = QPushButton(">|")
        self._fwd_btn.setToolTip("Step forward (Right arrow)")
        self._fwd_btn.clicked.connect(self.step_forward_clicked)
        layout.addWidget(self._fwd_btn)

        # Slider
        self._slider = QSlider(Qt.Horizontal)
        self._slider.setMinimum(0)
        self._slider.setMaximum(0)
        self._slider.sliderMoved.connect(self._on_slider_moved)
        layout.addWidget(self._slider, stretch=1)

        # Frame counter
        self._frame_label = QLabel("0/0")
        layout.addWidget(self._frame_label)

        # Time display
        self._time_label = QLabel("0.0s/0.0s")
        layout.addWidget(self._time_label)

        # Speed control
        self._speed_options = [0.25, 0.50, 0.75, 1.0]
        self._speed_index = 3  # default 1.0x
        self._speed_btn = QPushButton("1x")
        self._speed_btn.setToolTip("Playback speed")
        self._speed_btn.setFixedWidth(42)
        self._speed_btn.clicked.connect(self._on_speed_clicked)
        layout.addWidget(self._speed_btn)

        self._fps = 30.0
        self._suppress_slider = False

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    # -- public API -----------------------------------------------------------

    def set_range(self, total: int) -> None:
        """Set slider range to [0, total-1]."""
        self._slider.setMaximum(max(0, total - 1))

    def set_position(self, current: int, total: int, fps: float = 30.0) -> None:
        """Update position display.  Slider value is set without emitting signals."""
        self._fps = fps if fps > 0 else 30.0
        self._suppress_slider = True
        self._slider.setValue(current)
        self._suppress_slider = False
        self._frame_label.setText(f"{current}/{total}")
        cur_time = current / self._fps
        total_time = total / self._fps
        self._time_label.setText(f"{cur_time:.1f}s/{total_time:.1f}s")

    def set_playing(self, playing: bool) -> None:
        self._play_btn.setText("Pause" if playing else "Play")

    # -- internals ------------------------------------------------------------

    def _on_slider_moved(self, value: int) -> None:
        if not self._suppress_slider:
            self.seek_requested.emit(value)

    def _on_speed_clicked(self) -> None:
        """Cycle through speed options: 0.25x → 0.50x → 0.75x → 1x → 0.25x ..."""
        self._speed_index = (self._speed_index + 1) % len(self._speed_options)
        speed = self._speed_options[self._speed_index]
        label = f"{speed:g}x"
        self._speed_btn.setText(label)
        self.speed_changed.emit(speed)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"TransportBar {{ background: {t['sidebar_bg']}; border-top: 1px solid {t['border']}; }}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 4px 10px; border-radius: 3px; font-size: 11px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QLabel {{ color: {t['text_secondary']}; font-size: 11px; border: none; background: transparent; }}"
        )
        self._slider.setStyleSheet(
            f"QSlider::groove:horizontal {{"
            f"  background: {t['input_bg']}; height: 6px; border-radius: 3px;"
            f"}}"
            f"QSlider::handle:horizontal {{"
            f"  background: {t['brand_color']}; width: 12px; margin: -4px 0;"
            f"  border-radius: 6px;"
            f"}}"
            f"QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 3px; }}"
        )
