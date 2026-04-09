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


class TestPhasePoseSnapshots:
    """Tests for per-phase pose capture in SwingCoachCollector (Bead 2)."""

    def _make_fake_result(self, x_factor=30.0, hip_rotation=25.0, hip_hinge=40.0):
        """Build a minimal fake GolfPoseResult-like object."""
        class FakeResult:
            pass
        r = FakeResult()
        r.hip_rotation_deg = hip_rotation
        r.shoulder_rotation_deg = 50.0
        r.x_factor_deg = x_factor
        r.spine_angle_deg = 35.0
        r.spine_angle_vs_vertical_deg = 30.0
        r.torso_forward_bend_deg = 40.0
        r.torso_side_bend_deg = 5.0
        r.pelvis_forward_bend_deg = 10.0
        r.pelvis_side_bend_deg = 2.0
        r.left_knee_flex_deg = 160.0
        r.right_knee_flex_deg = 160.0
        r.hip_hinge_deg = hip_hinge
        r.left_arm_torso_angle_deg = 90.0
        r.right_arm_torso_angle_deg = 90.0
        r.left_elbow_angle_deg = 175.0
        r.right_elbow_angle_deg = 175.0
        r.left_wrist_angle_deg = 170.0
        r.right_wrist_angle_deg = 170.0
        r.com_sway_mm = 10.0
        return r

    def _make_collector_collecting(self):
        """Build a collector that's already in collecting mode."""
        from wbb_golf.coach.collector import SwingCoachCollector
        from wbb_golf.processing.swing import SwingPhase
        c = SwingCoachCollector()
        # Force collection mode without going through the full lifecycle
        c._collecting = True
        return c

    def test_pose_at_address_captured_on_first_frame(self):
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        r = self._make_fake_result(x_factor=10.0, hip_hinge=42.0)
        c.feed_pose(SwingPhase.ADDRESS, result=r)
        assert c._pose_at_address is not None
        assert c._pose_at_address.hip_hinge_deg == 42.0
        assert c._pose_at_address.x_factor_deg == 10.0

    def test_pose_at_address_not_overwritten_by_subsequent_frames(self):
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        r1 = self._make_fake_result(x_factor=10.0)
        r2 = self._make_fake_result(x_factor=15.0)
        c.feed_pose(SwingPhase.ADDRESS, result=r1)
        c.feed_pose(SwingPhase.ADDRESS, result=r2)
        # First value should be preserved
        assert c._pose_at_address.x_factor_deg == 10.0

    def test_pose_at_top_captured_on_transition(self):
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        r = self._make_fake_result(x_factor=52.0)
        c.feed_pose(SwingPhase.TRANSITION, result=r)
        assert c._pose_at_top is not None
        assert c._pose_at_top.x_factor_deg == 52.0

    def test_pose_at_impact_captured(self):
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        r = self._make_fake_result(x_factor=20.0)
        c.feed_pose(SwingPhase.IMPACT, result=r)
        assert c._pose_at_impact is not None
        assert c._pose_at_impact.x_factor_deg == 20.0

    def test_all_three_phases_captured_in_sequence(self):
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        r_addr = self._make_fake_result(hip_hinge=42.0)
        r_top = self._make_fake_result(hip_hinge=38.0)
        r_imp = self._make_fake_result(hip_hinge=40.0)
        c.feed_pose(SwingPhase.ADDRESS, result=r_addr)
        c.feed_pose(SwingPhase.BACKSWING, result=r_addr)  # not a snapshot phase
        c.feed_pose(SwingPhase.TRANSITION, result=r_top)
        c.feed_pose(SwingPhase.DOWNSWING, result=r_top)  # not a snapshot phase
        c.feed_pose(SwingPhase.IMPACT, result=r_imp)
        assert c._pose_at_address.hip_hinge_deg == 42.0
        assert c._pose_at_top.hip_hinge_deg == 38.0
        assert c._pose_at_impact.hip_hinge_deg == 40.0

    def test_legacy_scalar_kwargs_still_work(self):
        """Backward compat: old call pattern with scalar kwargs must still work."""
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        c.feed_pose(SwingPhase.ADDRESS, spine_angle=35.0, x_factor=10.0, com_sway_mm=5.0)
        # Legacy fields populated
        assert c._spine_at_address == 35.0
        assert c._peak_x_factor == 10.0
        assert c._com_sway_peak == 5.0
        # New snapshot field NOT populated (no result passed)
        assert c._pose_at_address is None

    def test_pose_snapshot_result_also_populates_legacy_fields(self):
        """Passing result= should populate BOTH new snapshots AND legacy fields."""
        from wbb_golf.processing.swing import SwingPhase
        c = self._make_collector_collecting()
        r = self._make_fake_result(x_factor=45.0)
        c.feed_pose(SwingPhase.ADDRESS, result=r)
        # New snapshot
        assert c._pose_at_address is not None
        # Legacy scalar
        assert c._spine_at_address == 35.0
        assert c._peak_x_factor == 45.0

    def test_pose_not_captured_when_not_collecting(self):
        """feed_pose is a no-op when collector is idle."""
        from wbb_golf.coach.collector import SwingCoachCollector
        from wbb_golf.processing.swing import SwingPhase
        c = SwingCoachCollector()  # not collecting by default
        r = self._make_fake_result()
        c.feed_pose(SwingPhase.ADDRESS, result=r)
        assert c._pose_at_address is None

    def test_from_result_populates_all_19_fields(self):
        from wbb_golf.coach.data_types import PoseAngleSnapshot
        r = self._make_fake_result()
        snap = PoseAngleSnapshot.from_result(r)
        # Spot-check a handful
        assert snap.hip_rotation_deg == 25.0
        assert snap.x_factor_deg == 30.0
        assert snap.spine_angle_vs_vertical_deg == 30.0
        assert snap.left_knee_flex_deg == 160.0
        assert snap.hip_hinge_deg == 40.0
        assert snap.right_wrist_angle_deg == 170.0
        assert snap.com_sway_mm == 10.0

    def test_from_result_handles_none(self):
        from wbb_golf.coach.data_types import PoseAngleSnapshot
        snap = PoseAngleSnapshot.from_result(None)
        assert snap.hip_rotation_deg is None
        assert snap.x_factor_deg is None
