"""Tests for session aggregator."""

import pytest

from wbb_golf.coach.data_types import SwingSnapshot, SwingAnalysis, Fault
from wbb_golf.coach.session import SessionAggregator


class TestSessionAggregator:
    def test_empty_session(self):
        sa = SessionAggregator()
        summary = sa.summarize()
        assert summary.swing_count == 0
        assert summary.avg_score is None

    def test_single_swing(self):
        sa = SessionAggregator()
        analysis = SwingAnalysis(
            snapshot=SwingSnapshot(),
            overall_score=75.0,
            faults=[Fault(id="reverse_pivot", name="Reverse Pivot",
                          severity=0.5, description="test")],
        )
        sa.add(analysis)
        summary = sa.summarize()
        assert summary.swing_count == 1
        assert summary.avg_score == 75.0
        assert summary.most_common_fault == "reverse_pivot"

    def test_multiple_swings_trend(self):
        sa = SessionAggregator()
        # First 3 swings: low scores
        for i in range(3):
            sa.add(SwingAnalysis(snapshot=SwingSnapshot(), overall_score=50.0))
        # Next 3 swings: high scores
        for i in range(3):
            sa.add(SwingAnalysis(snapshot=SwingSnapshot(), overall_score=80.0))

        summary = sa.summarize()
        assert summary.swing_count == 6
        assert summary.trend == "improving"

    def test_declining_trend(self):
        sa = SessionAggregator()
        for i in range(3):
            sa.add(SwingAnalysis(snapshot=SwingSnapshot(), overall_score=80.0))
        for i in range(3):
            sa.add(SwingAnalysis(snapshot=SwingSnapshot(), overall_score=50.0))

        summary = sa.summarize()
        assert summary.trend == "declining"

    def test_fault_counting(self):
        sa = SessionAggregator()
        for _ in range(5):
            sa.add(SwingAnalysis(
                snapshot=SwingSnapshot(),
                overall_score=60.0,
                faults=[
                    Fault(id="reverse_pivot", name="RP", severity=0.5, description="x"),
                    Fault(id="low_compression", name="LC", severity=0.3, description="y"),
                ],
            ))
        summary = sa.summarize()
        assert summary.fault_counts["reverse_pivot"] == 5
        assert summary.fault_counts["low_compression"] == 5

    def test_reset(self):
        sa = SessionAggregator()
        sa.add(SwingAnalysis(snapshot=SwingSnapshot(), overall_score=70.0))
        sa.reset()
        assert sa.swing_count == 0
        assert sa.latest is None

    def test_latest(self):
        sa = SessionAggregator()
        a1 = SwingAnalysis(snapshot=SwingSnapshot(), overall_score=70.0)
        a2 = SwingAnalysis(snapshot=SwingSnapshot(), overall_score=80.0)
        sa.add(a1)
        sa.add(a2)
        assert sa.latest is a2
