"""Settings dialog for the Swing Coach — player profiles and LLM configuration."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QSpinBox, QGroupBox, QPushButton, QCheckBox,
    QInputDialog, QMessageBox,
)
from PySide6.QtCore import Qt, Signal

from . import theme
from .responsive_layout import scrollable_body, fit_dialog
from ..coach.analyzer import SwingAnalyzer
from ..coach.profiles import ProfileStore, PlayerProfile


# Pre-configured LLM providers
_PROVIDERS = [
    ("Custom", "", ""),
    ("Anthropic", "https://api.anthropic.com/v1", "claude-sonnet-4-20250514"),
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o"),
    ("Ollama (local)", "http://localhost:11434/v1", "llama3"),
    ("Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
]


class CoachSettingsDialog(QDialog):
    """Configure player profiles and LLM settings for the Swing Coach."""

    profile_changed = Signal(object)  # PlayerProfile

    def __init__(self, analyzer: SwingAnalyzer, profile_store: ProfileStore,
                 parent=None) -> None:
        super().__init__(parent)
        self._analyzer = analyzer
        self._store = profile_store
        self.setWindowTitle("Swing Coach Settings")
        self.setMinimumWidth(420)
        self.setMinimumHeight(300)
        self.resize(520, 580)
        self.setSizeGripEnabled(True)

        dialog_layout = QVBoxLayout(self)
        layout = scrollable_body(dialog_layout)

        # --- Profile Selector Group ---
        profile_group = QGroupBox("Player Profile")
        profile_layout = QVBoxLayout(profile_group)

        # Profile picker row
        picker_row = QHBoxLayout()
        picker_row.addWidget(QLabel("Player:"))
        self._profile_combo = QComboBox()
        self._profile_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self._profile_combo.setMinimumWidth(140)
        self._profile_combo.currentIndexChanged.connect(self._on_profile_selected)
        picker_row.addWidget(self._profile_combo, stretch=1)

        new_btn = QPushButton("+")
        new_btn.setMinimumWidth(36)
        new_btn.setStyleSheet("QPushButton { min-width: 0px; padding: 4px 8px; }")
        new_btn.setToolTip("New player profile")
        new_btn.clicked.connect(self._on_new_profile)
        picker_row.addWidget(new_btn)

        self._del_btn = QPushButton("\u2212")  # minus sign
        self._del_btn.setMinimumWidth(36)
        self._del_btn.setStyleSheet("QPushButton { min-width: 0px; padding: 4px 8px; }")
        self._del_btn.setToolTip("Delete this profile")
        self._del_btn.clicked.connect(self._on_delete_profile)
        picker_row.addWidget(self._del_btn)

        profile_layout.addLayout(picker_row)

        # Name
        row = QHBoxLayout()
        row.addWidget(QLabel("Name:"))
        self._name = QLineEdit()
        self._name.setPlaceholderText("Player name")
        row.addWidget(self._name)
        profile_layout.addLayout(row)

        # Gender
        row = QHBoxLayout()
        row.addWidget(QLabel("Gender:"))
        self._gender = QComboBox()
        self._gender.addItems(["male", "female"])
        row.addWidget(self._gender)
        profile_layout.addLayout(row)

        # Handicap
        row = QHBoxLayout()
        row.addWidget(QLabel("Handicap:"))
        self._handicap = QSpinBox()
        self._handicap.setRange(-5, 54)
        row.addWidget(self._handicap)
        profile_layout.addLayout(row)

        # Active club
        row = QHBoxLayout()
        row.addWidget(QLabel("Active Club:"))
        self._club = QComboBox()
        clubs = [
            "driver", "3_wood", "5_wood", "7_wood",
            "4_iron", "5_iron", "6_iron", "7_iron", "8_iron", "9_iron",
            "pw", "gw", "sw", "lw",
        ]
        self._club.addItems(clubs)
        row.addWidget(self._club)
        profile_layout.addLayout(row)

        layout.addWidget(profile_group)

        # --- LLM Group ---
        llm_group = QGroupBox("AI Coach (Optional)")
        llm_layout = QVBoxLayout(llm_group)

        info = QLabel(
            "Connect any OpenAI-compatible LLM for natural language coaching tips. "
            "The coach works fully offline without this."
        )
        info.setWordWrap(True)
        self._info_label = info
        info.setStyleSheet("font-size: 10px;")
        llm_layout.addWidget(info)

        # Provider presets
        row = QHBoxLayout()
        row.addWidget(QLabel("Provider:"))
        self._provider = QComboBox()
        for name, _, _ in _PROVIDERS:
            self._provider.addItem(name)
        self._provider.currentIndexChanged.connect(self._on_provider_changed)
        row.addWidget(self._provider)
        llm_layout.addLayout(row)

        # Base URL
        row = QHBoxLayout()
        row.addWidget(QLabel("Base URL:"))
        self._base_url = QLineEdit()
        self._base_url.setPlaceholderText("https://api.openai.com/v1")
        self._base_url.setText(analyzer.llm.base_url)
        row.addWidget(self._base_url)
        llm_layout.addLayout(row)

        # API Key
        row = QHBoxLayout()
        row.addWidget(QLabel("API Key:"))
        self._api_key = QLineEdit()
        self._api_key.setEchoMode(QLineEdit.Password)
        self._api_key.setPlaceholderText("sk-...")
        row.addWidget(self._api_key)
        llm_layout.addLayout(row)

        # Model
        row = QHBoxLayout()
        row.addWidget(QLabel("Model:"))
        self._model = QLineEdit()
        self._model.setPlaceholderText("gpt-4o")
        self._model.setText(analyzer.llm.model)
        row.addWidget(self._model)
        llm_layout.addLayout(row)

        # Status
        self._llm_status = QLabel()
        self._llm_status.setStyleSheet("font-size: 10px;")
        self._update_llm_status()
        llm_layout.addWidget(self._llm_status)

        layout.addWidget(llm_group)

        # --- Buttons ---
        btn_row = QHBoxLayout()
        reset_btn = QPushButton("Reset Session")
        reset_btn.clicked.connect(self._on_reset_session)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch()

        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self._on_save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(save_btn)
        btn_row.addWidget(cancel_btn)
        dialog_layout.addLayout(btn_row)

        # Populate profiles
        self._populating = False
        self._populate_profiles()

        # Apply theme and listen for changes
        theme.get_notifier().theme_changed.connect(self.apply_theme)
        self.apply_theme()
        fit_dialog(self, 560, 640)

    def apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(
            f"QDialog {{ background: {t['dialog_bg']}; color: {t['text']}; }}"
            f"QGroupBox {{ color: {t['text']}; border: 1px solid {t['border']};"
            f"  border-radius: 4px; margin-top: 8px; padding-top: 14px; }}"
            f"QGroupBox::title {{ subcontrol-origin: margin; left: 8px;"
            f"  padding: 0 4px; color: {t['text']}; }}"
            f"QLabel {{ color: {t['text']}; }}"
            f"QLineEdit {{"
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
            f"QSpinBox {{"
            f"  background: {t['panel_bg']}; color: {t['text']};"
            f"  border: 1px solid {t['border']}; border-radius: 4px;"
            f"  padding: 4px 8px;"
            f"}}"
            f"QPushButton {{"
            f"  background: {t['button_bg']}; color: {t['text']}; border: none;"
            f"  padding: 6px 12px; border-radius: 4px; min-width: 70px;"
            f"}}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
            f"QCheckBox {{ color: {t['text']}; }}"
        )
        self._info_label.setStyleSheet(f"color: {t['text_muted']}; font-size: 10px;")
        self._llm_status.setStyleSheet(f"font-size: 10px; color: {t['text']};")
        self._update_llm_status()

    def _populate_profiles(self) -> None:
        """Fill the profile combo and select the active one."""
        self._populating = True
        self._profile_combo.clear()
        active = self._store.active
        select_idx = 0
        for i, p in enumerate(self._store.profiles):
            self._profile_combo.addItem(p.name, p.id)
            if p.id == active.id:
                select_idx = i
        self._profile_combo.setCurrentIndex(select_idx)
        self._populating = False
        self._load_profile(active)

    def _load_profile(self, profile: PlayerProfile) -> None:
        """Populate form fields from a profile."""
        self._name.setText(profile.name)
        self._gender.setCurrentText(profile.gender)
        self._handicap.setValue(profile.handicap)
        idx = self._club.findText(profile.active_club)
        if idx >= 0:
            self._club.setCurrentIndex(idx)
        self._del_btn.setEnabled(len(self._store.profiles) > 1)

    def _on_profile_selected(self, index: int) -> None:
        if self._populating or index < 0:
            return
        pid = self._profile_combo.itemData(index)
        if pid is None:
            return
        profile = self._store.set_active(pid)
        if profile:
            self._load_profile(profile)

    def _on_new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New Player Profile", "Player name:")
        if not ok or not name.strip():
            return
        profile = self._store.add(name.strip())
        self._populate_profiles()
        self.profile_changed.emit(profile)

    def _on_delete_profile(self) -> None:
        if len(self._store.profiles) <= 1:
            return
        current = self._store.active
        reply = QMessageBox.question(
            self, "Delete Profile",
            f"Delete profile \"{current.name}\"?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._store.delete(current.id)
            self._populate_profiles()
            self.profile_changed.emit(self._store.active)

    def _on_provider_changed(self, index: int) -> None:
        if index <= 0:
            return
        _, url, model = _PROVIDERS[index]
        self._base_url.setText(url)
        self._model.setText(model)

    def _update_llm_status(self) -> None:
        t = theme.current_theme()
        text_color = t['text']
        muted_color = t['text_muted']
        if self._analyzer.llm.is_configured:
            self._llm_status.setText(
                f"<span style='color:#00cc66'>Configured:</span> "
                f"<span style='color:{text_color}'>{self._analyzer.llm.model}</span>"
            )
        else:
            self._llm_status.setText(
                f"<span style='color:{muted_color}'>Not configured — coach runs offline only</span>"
            )
        self._llm_status.setTextFormat(Qt.RichText)

    def _on_save(self) -> None:
        # Update the active profile
        profile = self._store.active
        profile.name = self._name.text().strip() or profile.name
        profile.gender = self._gender.currentText()
        profile.handicap = self._handicap.value()
        profile.active_club = self._club.currentText()
        self._store.update(profile)

        # Apply to analyzer
        self._analyzer.gender = profile.gender
        self._analyzer.handicap = profile.handicap

        # Save LLM config
        url = self._base_url.text().strip()
        key = self._api_key.text().strip()
        model = self._model.text().strip()
        if url and key and model:
            self._analyzer.llm.configure(url, key, model)

        self.profile_changed.emit(profile)
        self.accept()

    def _on_reset_session(self) -> None:
        self._analyzer.reset_session()
        self.accept()
