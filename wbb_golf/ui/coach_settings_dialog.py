"""Settings dialog for the Swing Coach — user profile and LLM configuration."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QSpinBox, QGroupBox, QPushButton, QCheckBox,
)
from PySide6.QtCore import Qt

from ..coach.analyzer import SwingAnalyzer


# Pre-configured LLM providers
_PROVIDERS = [
    ("Custom", "", ""),
    ("Anthropic", "https://api.anthropic.com/v1", "claude-sonnet-4-20250514"),
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o"),
    ("Ollama (local)", "http://localhost:11434/v1", "llama3"),
    ("Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
]


class CoachSettingsDialog(QDialog):
    """Configure user profile and LLM settings for the Swing Coach."""

    def __init__(self, analyzer: SwingAnalyzer, parent=None) -> None:
        super().__init__(parent)
        self._analyzer = analyzer
        self.setWindowTitle("Swing Coach Settings")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)

        # --- Profile Group ---
        profile_group = QGroupBox("Golfer Profile")
        profile_layout = QVBoxLayout(profile_group)

        # Gender
        row = QHBoxLayout()
        row.addWidget(QLabel("Gender:"))
        self._gender = QComboBox()
        self._gender.addItems(["male", "female"])
        self._gender.setCurrentText(analyzer.gender)
        row.addWidget(self._gender)
        profile_layout.addLayout(row)

        # Handicap
        row = QHBoxLayout()
        row.addWidget(QLabel("Handicap:"))
        self._handicap = QSpinBox()
        self._handicap.setRange(-5, 54)
        self._handicap.setValue(analyzer.handicap)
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
        info.setStyleSheet("color: #888; font-size: 10px;")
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
        layout.addLayout(btn_row)

    def _on_provider_changed(self, index: int) -> None:
        if index <= 0:
            return
        _, url, model = _PROVIDERS[index]
        self._base_url.setText(url)
        self._model.setText(model)

    def _update_llm_status(self) -> None:
        if self._analyzer.llm.is_configured:
            self._llm_status.setText(
                f"<span style='color:#00cc66'>Configured:</span> "
                f"{self._analyzer.llm.model}"
            )
        else:
            self._llm_status.setText(
                "<span style='color:#888'>Not configured — coach runs offline only</span>"
            )
        self._llm_status.setTextFormat(Qt.RichText)

    def _on_save(self) -> None:
        self._analyzer.gender = self._gender.currentText()
        self._analyzer.handicap = self._handicap.value()

        # Save LLM config
        url = self._base_url.text().strip()
        key = self._api_key.text().strip()
        model = self._model.text().strip()
        if url and key and model:
            self._analyzer.llm.configure(url, key, model)

        self.accept()

    def _on_reset_session(self) -> None:
        self._analyzer.reset_session()
        self.accept()
