"""Tests for the rule engine."""

import pytest

from wbb_golf.coach.data_types import SwingSnapshot
from wbb_golf.coach.rule_engine import RuleEngine
from wbb_golf.processing.compression import CompressionResult


class TestRuleEngine:
    def test_no_faults_for_good_swing(self):
        engine = RuleEngine()
        snap = SwingSnapshot(
            peak_pct_right_backswing=60.0,
            pct_left_at_impact=75.0,
            transition_duration=0.15,
            compression=CompressionResult(
                peak_force_ratio=1.4, angle_deg=0, timestamp=0,
            ),
        )
        faults = engine.evaluate(snap, available={"force_plate"})
        assert len(faults) == 0

    def test_multiple_faults_detected(self):
        engine = RuleEngine()
        snap = SwingSnapshot(
            peak_pct_right_backswing=45.0,  # reverse pivot
            pct_left_at_impact=50.0,         # late weight shift
            transition_duration=0.8,         # slow transition
            compression=CompressionResult(
                peak_force_ratio=0.8, angle_deg=0, timestamp=0,
            ),  # low compression
        )
        faults = engine.evaluate(snap, available={"force_plate"})
        fault_ids = [f.id for f in faults]
        assert "reverse_pivot" in fault_ids
        assert "late_weight_shift" in fault_ids
        assert "slow_transition" in fault_ids
        assert "low_compression" in fault_ids

    def test_sorted_by_severity(self):
        engine = RuleEngine()
        snap = SwingSnapshot(
            peak_pct_right_backswing=40.0,   # severe
            transition_duration=0.45,        # mild
        )
        faults = engine.evaluate(snap, available={"force_plate"})
        assert len(faults) >= 2
        assert faults[0].severity >= faults[1].severity

    def test_pose_rules_skipped_without_pose(self):
        engine = RuleEngine()
        snap = SwingSnapshot(
            spine_angle_at_address=20.0,
            spine_angle_at_impact=5.0,  # would trigger early extension
        )
        faults = engine.evaluate(snap, available={"force_plate"})
        fault_ids = [f.id for f in faults]
        assert "early_extension" not in fault_ids

    def test_pose_rules_run_with_pose(self):
        engine = RuleEngine()
        snap = SwingSnapshot(
            spine_angle_at_address=20.0,
            spine_angle_at_impact=5.0,
        )
        faults = engine.evaluate(snap, available={"force_plate", "pose"})
        fault_ids = [f.id for f in faults]
        assert "early_extension" in fault_ids

    def test_default_available_is_force_plate(self):
        engine = RuleEngine()
        snap = SwingSnapshot(peak_pct_right_backswing=45.0)
        faults = engine.evaluate(snap)
        assert any(f.id == "reverse_pivot" for f in faults)
