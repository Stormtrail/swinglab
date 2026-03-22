"""Swing Coach dock panel — displays fault analysis, benchmarks, and session trends."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QPushButton, QFrame, QSizePolicy, QComboBox,
)
from PySide6.QtCore import Qt, Signal

from ..coach.data_types import SwingAnalysis, Fault, BenchmarkComparison
from ..coach.session import SessionSummary
from . import theme


class _SeverityBadge(QLabel):
    """Small colored badge for fault severity."""

    def __init__(self, severity: float, parent=None) -> None:
        super().__init__(parent)
        if severity >= 0.7:
            text, color = "HIGH", "#ff4444"
        elif severity >= 0.4:
            text, color = "MED", "#ffaa00"
        else:
            text, color = "LOW", "#44aa44"
        self.setText(text)
        self.setFixedWidth(40)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(
            f"background: {color}; color: #000; font-size: 10px; font-weight: bold;"
            f" border-radius: 3px; padding: 1px 4px;"
        )


class _BenchmarkBar(QWidget):
    """Horizontal bar showing where a value falls relative to benchmark."""

    def __init__(self, comp: BenchmarkComparison, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 1, 0, 1)
        layout.setSpacing(4)

        label = QLabel(comp.label)
        label.setFixedWidth(120)
        label.setStyleSheet("font-size: 11px;")
        layout.addWidget(label)

        value_text = f"{comp.value:.1f}" if comp.value is not None else "—"
        value_label = QLabel(value_text)
        value_label.setFixedWidth(50)
        value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        value_label.setStyleSheet("font-size: 11px; font-weight: bold;")
        layout.addWidget(value_label)

        # Visual bar
        bar = QFrame()
        bar.setFixedHeight(12)
        bar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        # Color by rating
        colors = {
            "elite": "#00cc66",
            "above": "#66bb6a",
            "average": "#888888",
            "below": "#cc4444",
        }
        bar_color = colors.get(comp.rating, "#888888")

        # Fill percentage (clamp to 10-100)
        pct = comp.percentile if comp.percentile is not None else 50.0
        fill_pct = max(10, min(100, pct))

        bar.setStyleSheet(
            f"QFrame {{"
            f"  background: qlineargradient(x1:0, x2:1,"
            f"    stop:0 {bar_color}, stop:{fill_pct/100:.2f} {bar_color},"
            f"    stop:{fill_pct/100 + 0.01:.2f} #333, stop:1 #333);"
            f"  border-radius: 3px;"
            f"}}"
        )
        layout.addWidget(bar, stretch=1)

        rating_label = QLabel(comp.rating)
        rating_label.setFixedWidth(45)
        rating_label.setAlignment(Qt.AlignCenter)
        rating_label.setStyleSheet(f"font-size: 10px; color: {bar_color};")
        layout.addWidget(rating_label)


class CoachPanel(QWidget):
    """Main Swing Coach panel widget for the dashboard dock."""

    settings_requested = Signal()
    profile_switched = Signal(str)  # profile_id
    add_player_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(6, 6, 6, 6)
        self._layout.setSpacing(6)

        # Header row
        header = QHBoxLayout()
        title = QLabel("Swing Coach")
        title.setStyleSheet("font-size: 14px; font-weight: bold;")
        header.addWidget(title)

        # Profile quick-switch dropdown
        self._profile_combo = QComboBox()
        self._profile_combo.setMinimumWidth(100)
        self._profile_combo.setMaximumWidth(160)
        self._profile_combo.setStyleSheet("font-size: 11px;")
        self._profile_combo.setToolTip("Switch player profile")
        self._profile_combo.currentIndexChanged.connect(self._on_profile_combo)
        header.addWidget(self._profile_combo)

        # Add Player button
        self._add_player_btn = QPushButton("+")
        self._add_player_btn.setFixedSize(24, 24)
        self._add_player_btn.setCursor(Qt.PointingHandCursor)
        self._add_player_btn.setToolTip("Add new player profile")
        self._add_player_btn.clicked.connect(self.add_player_requested)
        header.addWidget(self._add_player_btn)

        header.addStretch()

        self._score_label = QLabel("")
        self._score_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        header.addWidget(self._score_label)

        gear_btn = QPushButton("Settings")
        gear_btn.setFixedWidth(60)
        gear_btn.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        gear_btn.clicked.connect(self.settings_requested)
        header.addWidget(gear_btn)

        self._layout.addLayout(header)

        # Player info card
        self._player_info = QLabel("")
        self._player_info.setStyleSheet(
            "font-size: 11px; color: #aaa; padding: 4px 6px;"
            " background: #1a1a1a; border-radius: 4px; border: 1px solid #333;"
        )
        self._player_info.setVisible(False)
        self._layout.addWidget(self._player_info)

        # Club label
        self._club_label = QLabel("")
        self._club_label.setStyleSheet("font-size: 11px; color: #888;")
        self._layout.addWidget(self._club_label)

        self._populating_profiles = False

        # Scrollable content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll_widget = QWidget()
        self._content_layout = QVBoxLayout(self._scroll_widget)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(8)
        scroll.setWidget(self._scroll_widget)
        self._layout.addWidget(scroll, stretch=1)

        # Initial state
        self._show_waiting()

        theme.get_notifier().theme_changed.connect(self._apply_theme)
        self._apply_theme()

    def set_profiles(self, profiles: list, active_id: str) -> None:
        """Populate the profile quick-switch dropdown.

        *profiles* is a list of ``PlayerProfile`` objects (or any object with
        ``.id`` and ``.name`` attributes).
        """
        self._populating_profiles = True
        self._profile_combo.clear()
        select_idx = 0
        for i, p in enumerate(profiles):
            self._profile_combo.addItem(p.name, p.id)
            if p.id == active_id:
                select_idx = i
        self._profile_combo.setCurrentIndex(select_idx)
        self._populating_profiles = False

    def set_active_profile(self, name: str, gender: str, handicap: int,
                           active_club: str) -> None:
        """Display the active player's info card below the header."""
        club_display = active_club.replace("_", " ").title()
        self._player_info.setText(
            f"{name}  |  {gender.title()}  |  Handicap {handicap}  |  {club_display}"
        )
        self._player_info.setVisible(True)

    def _on_profile_combo(self, index: int) -> None:
        if self._populating_profiles or index < 0:
            return
        pid = self._profile_combo.itemData(index)
        if pid is not None:
            self.profile_switched.emit(pid)

    def _apply_theme(self) -> None:
        t = theme.current_theme()
        self.setStyleSheet(f"background: {t['panel_bg']}; color: {t['text']};")
        self._profile_combo.setStyleSheet(
            f"QComboBox {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: 1px solid {t['text_muted']}; border-radius: 3px;"
            f" padding: 2px 6px; font-size: 11px; }}"
            f"QComboBox::drop-down {{ border: none; }}"
            f"QComboBox::down-arrow {{ image: none; border: none; }}"
        )
        self._add_player_btn.setStyleSheet(
            f"QPushButton {{ background: {t['button_bg']}; color: {t['text']};"
            f" border: 1px solid {t['text_muted']}; border-radius: 4px;"
            f" font-size: 14px; font-weight: bold; }}"
            f"QPushButton:hover {{ background: {t['button_hover']}; }}"
        )
        self._player_info.setStyleSheet(
            f"font-size: 11px; color: {t['text_muted']}; padding: 4px 6px;"
            f" background: {t['button_bg']}; border-radius: 4px;"
            f" border: 1px solid {t['text_muted']};"
        )

    def _clear_content(self) -> None:
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _show_waiting(self) -> None:
        self._clear_content()
        self._score_label.setText("")
        self._club_label.setText("")
        msg = QLabel("Waiting for swing data...\n\nStep on the force plate and take a swing.")
        msg.setWordWrap(True)
        msg.setAlignment(Qt.AlignCenter)
        msg.setStyleSheet("color: #666; font-size: 12px; padding: 20px;")
        self._content_layout.addWidget(msg)
        self._content_layout.addStretch()

    def update_analysis(self, analysis: SwingAnalysis) -> None:
        """Update the panel with a new swing analysis."""
        self._clear_content()

        # Score
        score = analysis.overall_score
        if score is not None:
            color = "#00cc66" if score >= 75 else "#ffaa00" if score >= 50 else "#cc4444"
            self._score_label.setText(f"Score: {score:.0f}/100")
            self._score_label.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {color};")

        # Club
        club = analysis.snapshot.club or "driver"
        self._club_label.setText(f"Club: {club.replace('_', ' ').title()}")

        # Faults section
        if analysis.faults:
            faults_header = QLabel("FAULTS DETECTED")
            faults_header.setStyleSheet("font-size: 11px; font-weight: bold; color: #aaa; margin-top: 4px;")
            self._content_layout.addWidget(faults_header)

            for fault in analysis.faults:
                self._content_layout.addWidget(self._make_fault_widget(fault))

        # Benchmarks section
        if analysis.comparisons:
            bench_header = QLabel("BENCHMARKS")
            bench_header.setStyleSheet("font-size: 11px; font-weight: bold; color: #aaa; margin-top: 4px;")
            self._content_layout.addWidget(bench_header)

            if analysis.comparisons:
                group = analysis.comparisons[0].benchmark_group
                group_label = QLabel(f"vs {group}")
                group_label.setStyleSheet("font-size: 10px; color: #666;")
                self._content_layout.addWidget(group_label)

            for comp in analysis.comparisons:
                self._content_layout.addWidget(_BenchmarkBar(comp))

        # LLM narrative
        if analysis.llm_narrative:
            self._add_narrative(analysis.llm_narrative)

        self._content_layout.addStretch()

    def update_session(self, summary: SessionSummary) -> None:
        """Add session summary at the bottom of the panel."""
        if summary.swing_count < 2:
            return

        # Find and remove existing session widget
        for i in range(self._content_layout.count()):
            item = self._content_layout.itemAt(i)
            w = item.widget() if item else None
            if w and w.objectName() == "session_section":
                self._content_layout.removeWidget(w)
                w.deleteLater()
                break

        section = QWidget()
        section.setObjectName("session_section")
        sl = QVBoxLayout(section)
        sl.setContentsMargins(0, 4, 0, 0)
        sl.setSpacing(2)

        header = QLabel(f"SESSION ({summary.swing_count} swings)")
        header.setStyleSheet("font-size: 11px; font-weight: bold; color: #aaa;")
        sl.addWidget(header)

        if summary.avg_score is not None:
            trend_color = "#00cc66" if summary.trend == "improving" else (
                "#cc4444" if summary.trend == "declining" else "#888"
            )
            avg_label = QLabel(
                f"Avg Score: {summary.avg_score:.0f}    "
                f"Trend: <span style='color:{trend_color}'>{summary.trend}</span>"
            )
            avg_label.setTextFormat(Qt.RichText)
            avg_label.setStyleSheet("font-size: 11px;")
            sl.addWidget(avg_label)

        if summary.most_common_fault:
            count = summary.fault_counts.get(summary.most_common_fault, 0)
            fault_label = QLabel(
                f"Most Common: {summary.most_common_fault.replace('_', ' ').title()} "
                f"({count}/{summary.swing_count} swings)"
            )
            fault_label.setStyleSheet("font-size: 11px; color: #ffaa00;")
            sl.addWidget(fault_label)

        # Insert before the stretch
        idx = self._content_layout.count() - 1
        self._content_layout.insertWidget(max(0, idx), section)

    def update_narrative(self, text: str) -> None:
        """Update or add the LLM narrative section."""
        # Remove existing narrative widget
        for i in range(self._content_layout.count()):
            item = self._content_layout.itemAt(i)
            w = item.widget() if item else None
            if w and w.objectName() == "narrative_section":
                self._content_layout.removeWidget(w)
                w.deleteLater()
                break
        self._add_narrative(text)

    def _add_narrative(self, text: str) -> None:
        section = QWidget()
        section.setObjectName("narrative_section")
        sl = QVBoxLayout(section)
        sl.setContentsMargins(0, 4, 0, 0)
        sl.setSpacing(2)

        header = QLabel("AI COACH")
        header.setStyleSheet("font-size: 11px; font-weight: bold; color: #aaa;")
        sl.addWidget(header)

        narrative = QLabel(text)
        narrative.setWordWrap(True)
        narrative.setStyleSheet(
            "font-size: 11px; color: #ddd; padding: 6px; "
            "background: #1a1a2e; border-radius: 4px; border: 1px solid #333;"
        )
        sl.addWidget(narrative)

        idx = self._content_layout.count() - 1
        self._content_layout.insertWidget(max(0, idx), section)

    @staticmethod
    def _make_fault_widget(fault: Fault) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        # Name + severity row
        row = QHBoxLayout()
        name = QLabel(fault.name)
        name.setStyleSheet("font-size: 12px; font-weight: bold;")
        row.addWidget(name)
        row.addStretch()
        row.addWidget(_SeverityBadge(fault.severity))
        layout.addLayout(row)

        # Description
        desc = QLabel(fault.description)
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 10px; color: #bbb;")
        layout.addWidget(desc)

        # Suggestion
        if fault.suggestion:
            sug = QLabel(f"Drill: {fault.suggestion}")
            sug.setWordWrap(True)
            sug.setStyleSheet("font-size: 10px; color: #88bbff; font-style: italic;")
            layout.addWidget(sug)

        w.setStyleSheet(
            "QWidget { background: #1a1a1a; border-radius: 4px; "
            "border: 1px solid #333; }"
        )
        return w
