"""Data types for swing analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from ..processing.velocity import CoPVelocity
from ..processing.compression import CompressionResult
from ..processing.torque import TorqueSample


@dataclass
class PoseAngleSnapshot:
    """Pose angles captured at a specific swing phase.

    Populated at phase transitions (ADDRESS entry, TRANSITION entry,
    IMPACT entry) by SwingCoachCollector.feed_pose(). See
    docs/superpowers/specs/2026-04-09-pose-phase-snapshots-design.md
    """

    hip_rotation_deg: float | None = None
    shoulder_rotation_deg: float | None = None
    x_factor_deg: float | None = None
    spine_angle_deg: float | None = None  # legacy
    spine_angle_vs_vertical_deg: float | None = None
    torso_forward_bend_deg: float | None = None
    torso_side_bend_deg: float | None = None
    pelvis_forward_bend_deg: float | None = None
    pelvis_side_bend_deg: float | None = None
    left_knee_flex_deg: float | None = None
    right_knee_flex_deg: float | None = None
    hip_hinge_deg: float | None = None
    left_arm_torso_angle_deg: float | None = None
    right_arm_torso_angle_deg: float | None = None
    left_elbow_angle_deg: float | None = None
    right_elbow_angle_deg: float | None = None
    left_wrist_angle_deg: float | None = None
    right_wrist_angle_deg: float | None = None
    com_sway_mm: float | None = None

    @classmethod
    def from_result(cls, result) -> "PoseAngleSnapshot":
        """Build a PoseAngleSnapshot from a GolfPoseResult instance.

        Uses getattr with None default so this is robust against the
        result object being None or missing specific fields.
        """
        if result is None:
            return cls()
        return cls(
            hip_rotation_deg=getattr(result, "hip_rotation_deg", None),
            shoulder_rotation_deg=getattr(result, "shoulder_rotation_deg", None),
            x_factor_deg=getattr(result, "x_factor_deg", None),
            spine_angle_deg=getattr(result, "spine_angle_deg", None),
            spine_angle_vs_vertical_deg=getattr(result, "spine_angle_vs_vertical_deg", None),
            torso_forward_bend_deg=getattr(result, "torso_forward_bend_deg", None),
            torso_side_bend_deg=getattr(result, "torso_side_bend_deg", None),
            pelvis_forward_bend_deg=getattr(result, "pelvis_forward_bend_deg", None),
            pelvis_side_bend_deg=getattr(result, "pelvis_side_bend_deg", None),
            left_knee_flex_deg=getattr(result, "left_knee_flex_deg", None),
            right_knee_flex_deg=getattr(result, "right_knee_flex_deg", None),
            hip_hinge_deg=getattr(result, "hip_hinge_deg", None),
            left_arm_torso_angle_deg=getattr(result, "left_arm_torso_angle_deg", None),
            right_arm_torso_angle_deg=getattr(result, "right_arm_torso_angle_deg", None),
            left_elbow_angle_deg=getattr(result, "left_elbow_angle_deg", None),
            right_elbow_angle_deg=getattr(result, "right_elbow_angle_deg", None),
            left_wrist_angle_deg=getattr(result, "left_wrist_angle_deg", None),
            right_wrist_angle_deg=getattr(result, "right_wrist_angle_deg", None),
            com_sway_mm=getattr(result, "com_sway_mm", None),
        )


@dataclass
class SwingSnapshot:
    """All sensor data captured during one complete swing."""

    # Force plate time series
    cop_samples: list[CoPSample] = field(default_factory=list)
    phase_transitions: list[tuple[float, SwingPhase]] = field(default_factory=list)
    velocities: list[CoPVelocity] = field(default_factory=list)
    torques: list[TorqueSample] = field(default_factory=list)

    # Compression result (set when swing completes)
    compression: CompressionResult | None = None

    # Phase timing (seconds)
    backswing_duration: float | None = None
    transition_duration: float | None = None
    downswing_duration: float | None = None

    # Weight shift summary
    peak_pct_right_backswing: float | None = None
    pct_left_at_impact: float | None = None

    # Peak metrics
    peak_force_bw: float | None = None
    peak_cop_speed: float | None = None
    peak_torque_nm: float | None = None

    # Launch monitor (if available)
    ball_speed: float | None = None
    ball_spin: float | None = None
    ball_vla: float | None = None
    ball_hla: float | None = None
    ball_back_spin: float | None = None
    ball_side_spin: float | None = None
    club_speed: float | None = None
    club_path: float | None = None
    club_face: float | None = None
    club_aoa: float | None = None
    smash_factor: float | None = None

    # Pose (if available)
    spine_angle_at_address: float | None = None
    spine_angle_at_impact: float | None = None
    peak_x_factor: float | None = None
    com_sway_mm_peak: float | None = None

    # Per-phase pose snapshots (Bead 2)
    pose_at_address: PoseAngleSnapshot | None = None
    pose_at_top: PoseAngleSnapshot | None = None
    pose_at_impact: PoseAngleSnapshot | None = None

    # Meta
    club: str | None = None
    timestamp: float = 0.0
    bodyweight_kg: float | None = None


@dataclass
class Fault:
    """A detected swing fault."""

    id: str
    name: str
    severity: float  # 0.0 - 1.0
    description: str
    evidence: dict[str, Any] = field(default_factory=dict)
    suggestion: str = ""


@dataclass
class BenchmarkComparison:
    """How one metric compares to a reference group."""

    metric: str
    label: str  # human-readable metric name
    value: float | None
    benchmark_mean: float
    benchmark_group: str  # e.g., "PGA Tour Driver" or "10 HCP Male Driver"
    percentile: float | None = None  # 0-100
    rating: str = "average"  # "below", "average", "above", "elite"


@dataclass
class SwingAnalysis:
    """Complete analysis of a single swing."""

    snapshot: SwingSnapshot
    faults: list[Fault] = field(default_factory=list)
    comparisons: list[BenchmarkComparison] = field(default_factory=list)
    top_priority: Fault | None = None
    overall_score: float | None = None
    llm_narrative: str | None = None
    timestamp: float = 0.0
