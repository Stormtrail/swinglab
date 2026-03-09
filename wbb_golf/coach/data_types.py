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
