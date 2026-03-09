"""Swing analyzer — orchestrates rule engine, benchmarks, and scoring."""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, Signal, QRunnable, QThreadPool

from .data_types import SwingSnapshot, SwingAnalysis
from .rule_engine import RuleEngine
from .benchmarks import BenchmarkStore
from .comparison import BenchmarkComparer
from .session import SessionAggregator
from .llm_coach import LLMCoach


class _AnalysisTask(QRunnable):
    """Runs swing analysis off the main thread."""

    def __init__(self, analyzer: SwingAnalyzer, snapshot: SwingSnapshot) -> None:
        super().__init__()
        self._analyzer = analyzer
        self._snapshot = snapshot
        self.setAutoDelete(True)

    def run(self) -> None:
        self._analyzer._do_analyze(self._snapshot)


class SwingAnalyzer(QObject):
    """Orchestrates swing analysis: rules, benchmarks, scoring, LLM.

    Runs analysis in QThreadPool to avoid blocking the main thread.
    Emits ``analysis_ready`` when a swing analysis is complete.
    """

    analysis_ready = Signal(object)  # SwingAnalysis

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rule_engine = RuleEngine()
        self._benchmark_store = BenchmarkStore()
        self._comparer = BenchmarkComparer(self._benchmark_store)
        self._session = SessionAggregator()
        self._llm = LLMCoach()

        # User profile
        self.gender: str = "male"
        self.handicap: int = 15

    @property
    def session(self) -> SessionAggregator:
        return self._session

    @property
    def llm(self) -> LLMCoach:
        return self._llm

    def analyze(self, snapshot: SwingSnapshot) -> None:
        """Submit a swing for analysis (runs in thread pool)."""
        task = _AnalysisTask(self, snapshot)
        QThreadPool.globalInstance().start(task)

    def _do_analyze(self, snapshot: SwingSnapshot) -> None:
        """Actual analysis work (runs off main thread)."""
        # Determine available data sources
        available = {"force_plate"}
        if snapshot.spine_angle_at_address is not None:
            available.add("pose")
        if snapshot.club_speed is not None:
            available.add("launch")

        # Run rule engine
        faults = self._rule_engine.evaluate(snapshot, available)

        # Run benchmark comparison
        comparisons = self._comparer.compare(snapshot, self.gender, self.handicap)

        # Compute overall score (0-100)
        score = self._compute_score(faults, comparisons)

        top_priority = faults[0] if faults else None

        analysis = SwingAnalysis(
            snapshot=snapshot,
            faults=faults,
            comparisons=comparisons,
            top_priority=top_priority,
            overall_score=score,
            timestamp=time.monotonic(),
        )

        # Add to session
        self._session.add(analysis)

        # Emit result back to main thread
        self.analysis_ready.emit(analysis)

        # Fire LLM request if configured (async, result arrives later)
        if self._llm.is_configured:
            self._llm.request(
                analysis,
                gender=self.gender,
                handicap=self.handicap,
                callback=lambda text: self._on_llm_response(analysis, text),
            )

    def _on_llm_response(self, analysis: SwingAnalysis, text: str) -> None:
        """Called from LLM background thread when response arrives."""
        analysis.llm_narrative = text
        # Re-emit so UI can update with the narrative
        self.analysis_ready.emit(analysis)

    @staticmethod
    def _compute_score(faults, comparisons) -> float:
        """Compute a 0-100 swing score.

        Starts at 100, deducts for faults, adjusts for benchmarks.
        """
        score = 100.0

        # Deduct for faults (max deduction per fault = 15 points)
        for fault in faults:
            deduction = fault.severity * 15.0
            score -= deduction

        # Bonus/penalty from benchmark comparisons
        for comp in comparisons:
            if comp.rating == "elite":
                score += 2.0
            elif comp.rating == "above":
                score += 1.0
            elif comp.rating == "below":
                score -= 3.0

        return max(0.0, min(100.0, score))

    def reset_session(self) -> None:
        self._session.reset()
