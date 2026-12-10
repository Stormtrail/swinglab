"""Alternative, descriptive views of the same grouped force measurements."""
from collections import deque

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QLabel, QGridLayout, QProgressBar, QVBoxLayout
from . import theme


class FootLoadWidget(QWidget):
    """Two large numeric/bars readouts; no good/bad targets or scoring."""
    def __init__(self):
        super().__init__()
        layout = QGridLayout(self)
        self._labels = []
        self._bars = []
        for i, name in enumerate(("Left", "Right")):
            label = QLabel(f"{name}: —")
            label.setAlignment(Qt.AlignCenter)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setOrientation(Qt.Vertical)
            bar.setStyleSheet("QProgressBar { background: #777777; border: 1px solid #777777; border-radius: 4px; }"
                              f"QProgressBar::chunk {{ background: {('#66aaff', '#ff8877')[i]}; }}")
            layout.addWidget(label, 0, i)
            layout.addWidget(bar, 1, i)
            self._labels.append(label)
            self._bars.append(bar)
        self.setToolTip("Share of combined vertical load; not actual force per unit area.")

    def update(self, sample):
        for i, (name, pct) in enumerate(zip(("Left", "Right"), (sample.pct_left, sample.pct_right))):
            self._labels[i].setText(f"{name}: {pct:.0f}%")
            self._bars[i].setValue(round(pct))

    def clear_data(self):
        for i, name in enumerate(("Left", "Right")):
            self._labels[i].setText(f"{name}: —")
            self._bars[i].reset()


class QuadrantLoadWidget(QWidget):
    """Four discrete grouped readings, with fixed percentage intensity."""
    def __init__(self):
        super().__init__()
        layout = QGridLayout(self)
        self._cells = []
        for i, name in enumerate(("Left front", "Right front", "Left back", "Right back")):
            label = QLabel(f"{name}\\n—")
            label.setAlignment(Qt.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label, i // 2, i % 2)
            self._cells.append(label)
        self.setToolTip("Share of combined load in each of the four displayed sensor groups.")

    def update(self, sample):
        loads = (sample.raw.top_left, sample.raw.top_right, sample.raw.bottom_left, sample.raw.bottom_right)
        for i, (name, load) in enumerate(zip(("Left front", "Right front", "Left back", "Right back"), loads)):
            pct = min(100, max(0, 100 * load / sample.total_kg)) if sample.total_kg > 0 else 0
            self._cells[i].setText(f"{name}\\n{pct:.0f}%")
            background = f"#{int(35+2*pct):02x}{int(55+1.5*pct):02x}64"
            foreground = theme.readable_color("white", background)
            self._cells[i].setStyleSheet(f"background: {background}; color: {foreground}; border-radius: 5px; font-weight: bold;")

    def clear_data(self):
        for label, name in zip(self._cells, ("Left front", "Right front", "Left back", "Right back")):
            label.setText(f"{name}\\n—")
            label.setStyleSheet("")


class VerticalLoadWidget(pg.PlotWidget):
    """Total vertical load history in kg-equivalent sensor units."""
    def __init__(self):
        super().__init__()
        self._points = deque(maxlen=1000)
        self._line = self.plot(pen=pg.mkPen("#66aaff", width=2))
        self.setLabel("left", "Total load", units="kg")
        self.setLabel("bottom", "Time", units="s")
        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        colors = theme.current_theme()
        self.setBackground(colors["plot_bg"])
        for name in ("left", "bottom"):
            self.getAxis(name).setTextPen(colors["plot_fg"])

    def update(self, sample):
        if self._points and sample.timestamp < self._points[-1][0]:
            self.clear_data()
        self._points.append((sample.timestamp, sample.total_kg))
        while self._points and self._points[0][0] < sample.timestamp - 10:
            self._points.popleft()
        if self.isVisible():
            times, loads = zip(*self._points)
            self._line.setData([t - times[0] for t in times], loads, connect='finite')

    def mark_gap(self, timestamp):
        if self._points and timestamp < self._points[-1][0]:
            self.clear_data()
        self._points.append((timestamp, float("nan")))
        while self._points and self._points[0][0] < timestamp - 10:
            self._points.popleft()
        if self.isVisible():
            times, loads = zip(*self._points)
            self._line.setData([t - times[0] for t in times], loads, connect="finite")

    def clear_data(self):
        self._points.clear()
        self._line.clear()
