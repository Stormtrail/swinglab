"""Session aggregator — tracks trends across multiple swings."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .data_types import SwingAnalysis


@dataclass
class SessionSummary:
    """Summary statistics for a practice session."""
    swing_count: int = 0
    avg_score: float | None = None
    scores: list[float] = field(default_factory=list)
    fault_counts: dict[str, int] = field(default_factory=dict)
    most_common_fault: str | None = None
    trend: str = "stable"  # "improving", "declining", "stable"


class SessionAggregator:
    """Accumulates swing analyses over a session and computes trends."""

    def __init__(self) -> None:
        self._analyses: list[SwingAnalysis] = []
        self._fault_counter: Counter = Counter()

    def add(self, analysis: SwingAnalysis) -> None:
        self._analyses.append(analysis)
        for fault in analysis.faults:
            self._fault_counter[fault.id] += 1

    def summarize(self) -> SessionSummary:
        n = len(self._analyses)
        if n == 0:
            return SessionSummary()

        scores = [a.overall_score for a in self._analyses if a.overall_score is not None]
        avg_score = sum(scores) / len(scores) if scores else None

        # Determine trend from last 3 vs first 3 scores
        trend = "stable"
        if len(scores) >= 4:
            first_half = scores[:len(scores) // 2]
            second_half = scores[len(scores) // 2:]
            avg_first = sum(first_half) / len(first_half)
            avg_second = sum(second_half) / len(second_half)
            diff = avg_second - avg_first
            if diff > 3:
                trend = "improving"
            elif diff < -3:
                trend = "declining"

        most_common = self._fault_counter.most_common(1)
        most_common_fault = most_common[0][0] if most_common else None

        return SessionSummary(
            swing_count=n,
            avg_score=avg_score,
            scores=scores,
            fault_counts=dict(self._fault_counter),
            most_common_fault=most_common_fault,
            trend=trend,
        )

    def reset(self) -> None:
        self._analyses.clear()
        self._fault_counter.clear()

    @property
    def swing_count(self) -> int:
        return len(self._analyses)

    @property
    def latest(self) -> SwingAnalysis | None:
        return self._analyses[-1] if self._analyses else None
