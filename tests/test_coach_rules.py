"""Tests for swing coach fault detection rules."""

import pytest

from wbb_golf.coach.data_types import SwingSnapshot, Fault
from wbb_golf.coach.rules.weight_shift import (
    check_reverse_pivot,
    check_late_weight_shift,
    check_weight_shift_timing,
)
from wbb_golf.coach.rules.pressure_pattern import (
    check_compression,
    check_balance_at_finish,
)
from wbb_golf.coach.rules.early_extension import check_early_extension
from wbb_golf.coach.rules.loss_of_posture import check_loss_of_posture
from wbb_golf.coach.rules.sway_slide import check_sway, check_slide
from wbb_golf.processing.compression import CompressionResult


# --- Reverse Pivot ---

class TestReversePivot:
    def test_good_weight_shift_no_fault(self):
        snap = SwingSnapshot(peak_pct_right_backswing=60.0)
        assert check_reverse_pivot(snap) is None

    def test_borderline_no_fault(self):
        snap = SwingSnapshot(peak_pct_right_backswing=52.0)
        assert check_reverse_pivot(snap) is None

    def test_reverse_pivot_detected(self):
        snap = SwingSnapshot(peak_pct_right_backswing=48.0)
        fault = check_reverse_pivot(snap)
        assert fault is not None
        assert fault.id == "reverse_pivot"
        assert fault.severity > 0

    def test_severe_reverse_pivot(self):
        snap = SwingSnapshot(peak_pct_right_backswing=40.0)
        fault = check_reverse_pivot(snap)
        assert fault is not None
        assert fault.severity > 0.5

    def test_no_data_no_fault(self):
        snap = SwingSnapshot()
        assert check_reverse_pivot(snap) is None


# --- Late Weight Shift ---

class TestLateWeightShift:
    def test_good_shift_no_fault(self):
        snap = SwingSnapshot(pct_left_at_impact=75.0)
        assert check_late_weight_shift(snap) is None

    def test_late_shift_detected(self):
        snap = SwingSnapshot(pct_left_at_impact=50.0)
        fault = check_late_weight_shift(snap)
        assert fault is not None
        assert fault.id == "late_weight_shift"

    def test_borderline_no_fault(self):
        snap = SwingSnapshot(pct_left_at_impact=60.0)
        assert check_late_weight_shift(snap) is None

    def test_no_data_no_fault(self):
        snap = SwingSnapshot()
        assert check_late_weight_shift(snap) is None


# --- Weight Shift Timing ---

class TestWeightShiftTiming:
    def test_fast_transition_no_fault(self):
        snap = SwingSnapshot(transition_duration=0.15)
        assert check_weight_shift_timing(snap) is None

    def test_slow_transition_detected(self):
        snap = SwingSnapshot(transition_duration=0.6)
        fault = check_weight_shift_timing(snap)
        assert fault is not None
        assert fault.id == "slow_transition"

    def test_no_data_no_fault(self):
        snap = SwingSnapshot()
        assert check_weight_shift_timing(snap) is None


# --- Compression ---

class TestCompression:
    def test_good_compression_no_fault(self):
        snap = SwingSnapshot(
            compression=CompressionResult(peak_force_ratio=1.4, angle_deg=0, timestamp=0)
        )
        assert check_compression(snap) is None

    def test_low_compression(self):
        snap = SwingSnapshot(
            compression=CompressionResult(peak_force_ratio=0.9, angle_deg=0, timestamp=0)
        )
        fault = check_compression(snap)
        assert fault is not None
        assert fault.id == "low_compression"

    def test_excessive_compression(self):
        snap = SwingSnapshot(
            compression=CompressionResult(peak_force_ratio=2.3, angle_deg=0, timestamp=0)
        )
        fault = check_compression(snap)
        assert fault is not None
        assert fault.id == "excessive_compression"

    def test_no_data_no_fault(self):
        snap = SwingSnapshot()
        assert check_compression(snap) is None


# --- Early Extension ---

class TestEarlyExtension:
    def test_stable_spine_no_fault(self):
        snap = SwingSnapshot(spine_angle_at_address=20.0, spine_angle_at_impact=18.0)
        assert check_early_extension(snap) is None

    def test_early_extension_detected(self):
        snap = SwingSnapshot(spine_angle_at_address=20.0, spine_angle_at_impact=12.0)
        fault = check_early_extension(snap)
        assert fault is not None
        assert fault.id == "early_extension"

    def test_no_pose_no_fault(self):
        snap = SwingSnapshot()
        assert check_early_extension(snap) is None


# --- Loss of Posture ---

class TestLossOfPosture:
    def test_stable_posture_no_fault(self):
        snap = SwingSnapshot(spine_angle_at_address=20.0, spine_angle_at_impact=17.0)
        assert check_loss_of_posture(snap) is None

    def test_loss_detected(self):
        snap = SwingSnapshot(spine_angle_at_address=20.0, spine_angle_at_impact=5.0)
        fault = check_loss_of_posture(snap)
        assert fault is not None
        assert fault.id == "loss_of_posture"

    def test_hunching_detected(self):
        snap = SwingSnapshot(spine_angle_at_address=15.0, spine_angle_at_impact=30.0)
        fault = check_loss_of_posture(snap)
        assert fault is not None
        assert "hunching" in fault.description


# --- Sway ---

class TestSway:
    def test_no_sway(self):
        snap = SwingSnapshot(com_sway_mm_peak=15.0)
        assert check_sway(snap) is None

    def test_sway_detected(self):
        snap = SwingSnapshot(com_sway_mm_peak=45.0)
        fault = check_sway(snap)
        assert fault is not None
        assert fault.id == "sway"


# --- Slide ---

class TestSlide:
    def test_normal_shift_no_slide(self):
        snap = SwingSnapshot(pct_left_at_impact=75.0)
        assert check_slide(snap) is None

    def test_slide_detected(self):
        snap = SwingSnapshot(pct_left_at_impact=90.0)
        fault = check_slide(snap)
        assert fault is not None
        assert fault.id == "slide"
