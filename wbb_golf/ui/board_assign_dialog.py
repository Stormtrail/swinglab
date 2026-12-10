"""Board assignment dialog for dual Wii Balance Board setup."""

from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont

from ..board.base import BoardBackend, is_unloaded_for_tare
import math
from . import theme


class BoardAssignDialog(QDialog):
    """Modal dialog to assign two WBBs to left/right feet.

    Guides the user: "step on left board" then "step on right board".
    After exec(), use left_backend / right_backend to get the result.
    """

    POLL_MS = 100
    WEIGHT_THRESHOLD = 5.0  # kg to register a step

    def __init__(self, board_a: BoardBackend, board_b: BoardBackend,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Assign Balance Boards")
        self.setMinimumWidth(420)
        self.setMinimumHeight(250)
        self.setModal(True)

        self._board_a = board_a
        self._board_b = board_b
        self._left: BoardBackend | None = None
        self._right: BoardBackend | None = None
        self._phase = "left"
        self._last_empty = None

        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(32, 32, 32, 32)

        self._instruction = QLabel("Step on the board under your LEFT foot")
        self._instruction.setAlignment(Qt.AlignCenter)
        self._instruction.setFont(QFont("", 16, QFont.Bold))
        self._instruction.setWordWrap(True)
        layout.addWidget(self._instruction)

        self._detail = QLabel("Apply enough weight for detection")
        self._detail.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._detail)

        self._status = QLabel("")
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setStyleSheet("color: gray;")
        layout.addWidget(self._status)

        self._timer = QTimer()
        self._timer.timeout.connect(self._poll)
        self._timer.start(self.POLL_MS)

        self._apply_theme()

    def _apply_theme(self):
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
        )

    def _poll(self):
        a_reading = self._board_a.read()
        b_reading = self._board_b.read()

        # Missing data is not proof that a board is unloaded.
        if a_reading is None or b_reading is None:
            return
        a_total, b_total = a_reading.total, b_reading.total
        if not all(math.isfinite(v) for v in (a_total, b_total, a_reading.timestamp, b_reading.timestamp)):
            return

        self._status.setText(
            f"Board A: {a_total:.1f} kg  |  Board B: {b_total:.1f} kg"
        )

        if self._phase == "left":
            if a_total > self.WEIGHT_THRESHOLD and b_total < self.WEIGHT_THRESHOLD:
                self._left = self._board_a
                self._right = self._board_b
                self._advance_to_right()
            elif b_total > self.WEIGHT_THRESHOLD and a_total < self.WEIGHT_THRESHOLD:
                self._left = self._board_b
                self._right = self._board_a
                self._advance_to_right()

        elif self._phase == "right":
            right_board = self._right
            if right_board is self._board_a:
                right_total = a_total
            else:
                right_total = b_total
            if right_total > self.WEIGHT_THRESHOLD:
                self._phase = "unloaded"
                self._instruction.setText("Step off BOTH boards")
                self._detail.setText("Assignment complete; wait for unloaded readings before tare.")

        elif self._phase == "unloaded":
            if not (is_unloaded_for_tare(a_reading) and is_unloaded_for_tare(b_reading)):
                self._last_empty = None
                return
            pair = (a_reading.timestamp, b_reading.timestamp)
            if self._last_empty is not None and all(a > b for a, b in zip(pair, self._last_empty)):
                self._timer.stop()
                self.accept()
            elif self._last_empty is None:
                self._last_empty = pair

    def _advance_to_right(self):
        self._phase = "right"
        self._instruction.setText(
            "Now step on the board under your RIGHT foot"
        )
        self._detail.setText("Keep standing on both boards")

    @property
    def left_backend(self) -> BoardBackend | None:
        return self._left

    @property
    def right_backend(self) -> BoardBackend | None:
        return self._right

    def done(self, result):
        self._timer.stop()
        super().done(result)
