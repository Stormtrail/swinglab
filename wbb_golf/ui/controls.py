"""Control panel with Record, Playback, and Settings buttons."""

from PySide6.QtWidgets import QWidget, QPushButton, QLabel, QComboBox
from PySide6.QtCore import Signal, Qt

from . import theme
from .responsive_layout import FlowLayout


class ControlsWidget(QWidget):
    """Toolbar-style control panel emitting signals on user actions."""

    record_clicked = Signal()
    playback_clicked = Signal()
    calibrate_clicked = Signal()
    details_clicked = Signal(bool)
    settings_clicked = Signal()
    obs_clicked = Signal()
    profile_switched = Signal(str)  # profile_id
    add_player_clicked = Signal()
    coach_settings_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = FlowLayout(self)

        # Brand label
        self._brand = QLabel("Shanktuary Swing Lab")
        layout.addWidget(self._brand)

        # Add Player button — prominent, always visible
        self._add_player_btn = QPushButton("+ Add Player")
        self._add_player_btn.setCursor(Qt.PointingHandCursor)
        self._add_player_btn.setToolTip("Create a new player profile")
        self._add_player_btn.clicked.connect(self.add_player_clicked.emit)
        layout.addWidget(self._add_player_btn)

        # Player profile dropdown
        self._profile_combo = QComboBox()
        self._profile_combo.setMinimumWidth(130)
        self._profile_combo.setMaximumWidth(200)
        self._profile_combo.setToolTip("Switch player profile")
        self._profile_combo.setAccessibleName("Player profile")
        self._profile_combo.currentIndexChanged.connect(self._on_profile_combo)
        layout.addWidget(self._profile_combo)
        self._populating_profiles = False

        self._record_btn = QPushButton("Recording Studio")
        self._record_btn.clicked.connect(self.record_clicked.emit)
        layout.addWidget(self._record_btn)

        self._playback_btn = QPushButton("Swing Replay...")
        self._playback_btn.clicked.connect(self.playback_clicked.emit)
        layout.addWidget(self._playback_btn)

        self._calibrate_btn = QPushButton("Calibrate Stance")
        self._calibrate_btn.clicked.connect(self.calibrate_clicked.emit)
        layout.addWidget(self._calibrate_btn)

        self._details_btn = QPushButton("Show Details")
        self._details_btn.setCheckable(True)
        self._details_btn.clicked.connect(self._on_details_toggle)
        layout.addWidget(self._details_btn)

        # OBS Overlay button
        self._obs_btn = QPushButton("OBS Overlay")
        self._obs_btn.setCursor(Qt.PointingHandCursor)
        self._obs_btn.setToolTip(
            "Stream live metrics to OBS as a browser source"
        )
        self._obs_btn.clicked.connect(self.obs_clicked.emit)
        layout.addWidget(self._obs_btn)

        self._settings_btn = QPushButton("Settings")
        self._settings_btn.setCursor(Qt.PointingHandCursor)
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.clicked.connect(self.settings_clicked.emit)
        layout.addWidget(self._settings_btn)

        self._theme_combo = QComboBox()
        self._theme_combo.setMinimumWidth(90)
        self._theme_combo.setMaximumWidth(120)
        self._theme_combo.setCursor(Qt.PointingHandCursor)
        self._theme_combo.setToolTip("Select color theme")
        self._theme_combo.setAccessibleName("Color theme")
        self._switching_theme = False
        for mode in theme.available_themes():
            self._theme_combo.addItem(theme.THEME_LABELS[mode], mode.value)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_combo)
        layout.addWidget(self._theme_combo)

        self._status = QLabel("Disconnected")
        self._status.setMaximumWidth(340)
        self._status_full_text = "Disconnected"
        self._status_color = "gray"
        layout.addWidget(self._status)
        self._data_state = QLabel("No live force data")
        self._data_state.setAccessibleName("Force data status")
        self._data_state.setMaximumWidth(290)
        self._data_fresh = False
        layout.addWidget(self._data_state)

        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def set_status(self, text: str, color: str = "gray") -> None:
        self._status_full_text = text
        self._status.setToolTip(text)
        self._status_color = color
        self._apply_status_theme()
        self._apply_data_theme()
        self.updateGeometry()

    def set_data_state(self, text: str, fresh: bool = False) -> None:
        if self._data_state.toolTip() == text and self._data_fresh == fresh:
            return
        self._data_state.setToolTip(text)
        self._data_state.setText(text)
        self._data_fresh = fresh
        self._apply_data_theme()

    def _apply_data_theme(self) -> None:
        t = theme.current_theme()
        color = theme.readable_color("#00cc66" if self._data_fresh else "orange", t["window_bg"])
        self._data_state.setStyleSheet(f"color: {color}; padding: 2px 4px;")
        text = self._data_state.toolTip() or self._data_state.text()
        self._data_state.setText(self._data_state.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 278))

    def _apply_status_theme(self) -> None:
        color = theme.readable_color(self._status_color, theme.current_theme()["window_bg"])
        self._status.setStyleSheet(f"color: {color}; padding: 2px 4px;")
        self._status.setText(self._status.fontMetrics().elidedText(
            self._status_full_text, Qt.TextElideMode.ElideMiddle, 320))

    def _on_details_toggle(self, checked: bool) -> None:
        self.set_details_visible(checked)
        self.details_clicked.emit(checked)

    def set_details_visible(self, visible: bool) -> None:
        self._details_btn.setChecked(visible)
        self._details_btn.setText("Hide Details" if visible else "Show Details")

    def set_recording(self, active: bool) -> None:
        """Disable the Recording button while in recording mode."""
        self._record_btn.setEnabled(not active)

    def set_review_mode(self, active: bool) -> None:
        """Disable record/playback buttons while in review mode."""
        self._record_btn.setEnabled(not active)
        self._playback_btn.setEnabled(not active)
        self._playback_btn.setText("In Review..." if active else "Swing Replay...")

    def set_profiles(self, profiles: list, active_id: str) -> None:
        """Populate the profile quick-switch dropdown."""
        self._populating_profiles = True
        self._profile_combo.clear()
        if not profiles:
            self._profile_combo.addItem("No players yet")
            self._profile_combo.setEnabled(False)
        else:
            self._profile_combo.setEnabled(True)
            select_idx = 0
            for i, p in enumerate(profiles):
                self._profile_combo.addItem(p.name, p.id)
                if p.id == active_id:
                    select_idx = i
            self._profile_combo.setCurrentIndex(select_idx)
        self._populating_profiles = False

    def _on_profile_combo(self, index: int) -> None:
        if self._populating_profiles or index < 0:
            return
        pid = self._profile_combo.itemData(index)
        if pid is not None:
            self.profile_switched.emit(pid)

    def _on_theme_combo(self, index: int) -> None:
        if self._switching_theme or index < 0:
            return
        mode_val = self._theme_combo.itemData(index)
        if mode_val is not None:
            theme.set_mode(theme.ThemeMode(mode_val))

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self._brand.setStyleSheet(
            f"font-size: 13px; font-weight: bold; color: {t['text']};"
            f" padding-right: 10px;"
        )
        # Sync theme combo selection without triggering set_mode again.
        self._switching_theme = True
        for i in range(self._theme_combo.count()):
            if self._theme_combo.itemData(i) == theme.current_mode().value:
                self._theme_combo.setCurrentIndex(i)
                break
        self._switching_theme = False
        self._settings_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: 1px solid {t['text_muted']}; border-radius: 4px;"
            f" padding: 5px 10px; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QPushButton:focus {{ border: 2px solid {t['text']}; }}"
        )
        combo_style = (
            f"QComboBox {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: 1px solid {t['text_muted']}; border-radius: 4px;"
            f" font-size: 11px; padding: 2px 6px; }}"
        )
        self._theme_combo.setStyleSheet(combo_style)
        self._add_player_btn.setStyleSheet(
            f"QPushButton {{ background: #2a6e2a; color: #ffffff;"
            f" border: 1px solid #3a8e3a; border-radius: 4px;"
            f" font-size: 11px; padding: 4px 10px; font-weight: bold; }}"
            f"QPushButton:hover {{ background: #3a8e3a; }}"
        )
        self._profile_combo.setStyleSheet(combo_style)
        self._apply_status_theme()
        self._apply_data_theme()
