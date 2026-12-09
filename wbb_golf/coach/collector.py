"""Swing data collector — buffers per-swing data from the _tick() loop."""

from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QObject, Signal

from ..processing.cop import CoPSample
from ..processing.swing import SwingPhase
from ..processing.velocity import CoPVelocity
from ..processing.compression import CompressionResult
from ..processing.torque import TorqueSample
from .data_types import SwingSnapshot, PoseAngleSnapshot


class SwingCoachCollector(QObject):
    """Collects data during a swing and emits a snapshot when complete.

    Call ``feed()`` from _tick() — it is O(1) per call (just appends to a list).
    When phase transitions to FOLLOW_THROUGH, it snapshots all buffered data
    and emits ``swing_complete``.
    """

    swing_complete = Signal(object)  # SwingSnapshot

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._samples: list[CoPSample] = []
        self._velocities: list[CoPVelocity] = []
        self._torques: list[TorqueSample] = []
        self._phase_transitions: list[tuple[float, SwingPhase]] = []
        self._prev_phase: SwingPhase = SwingPhase.IDLE
        self._compression: CompressionResult | None = None

        # Pose tracking (updated per-frame)
        self._spine_at_address: float | None = None
        self._spine_at_impact: float | None = None
        self._peak_x_factor: float | None = None
        self._com_sway_peak: float | None = None

        # Per-phase pose snapshots (Bead 2)
        self._pose_at_address = None  # type: PoseAngleSnapshot | None
        self._pose_at_top = None      # type: PoseAngleSnapshot | None
        self._pose_at_impact = None   # type: PoseAngleSnapshot | None

        # Peak tracking
        self._peak_pct_right: float = 0.0
        self._pct_left_at_impact: float | None = None
        self._peak_force_bw: float = 0.0
        self._peak_cop_speed: float = 0.0
        self._peak_torque: float = 0.0

        # Nova shot data (set externally)
        self._nova_data: dict[str, Any] = {}

        # Active club
        self.active_club: str = "driver"

        # Bodyweight
        self._bodyweight_kg: float | None = None

        self._collecting = False
        self._swing_start: float = 0.0

    def feed(self, sample: CoPSample, phase: SwingPhase,
             velocity: CoPVelocity | None = None,
             torque: TorqueSample | None = None,
             compression: CompressionResult | None = None) -> None:
        """Feed one tick's data. Called from main thread at ~60 Hz."""
        # Track phase transitions
        if phase != self._prev_phase:
            self._phase_transitions.append((sample.timestamp, phase))

            if phase == SwingPhase.ADDRESS:
                self._start_collecting(sample.timestamp)
            elif phase == SwingPhase.FOLLOW_THROUGH and self._collecting:
                self._finalize(sample.timestamp)
            self._prev_phase = phase

        if not self._collecting:
            return

        # Buffer data (O(1) appends)
        self._samples.append(sample)
        if velocity is not None:
            self._velocities.append(velocity)
            self._peak_cop_speed = max(self._peak_cop_speed, velocity.speed)
        if torque is not None:
            self._torques.append(torque)
            self._peak_torque = max(self._peak_torque, abs(torque.torque_nm))
        if compression is not None:
            self._compression = compression

        # Track peaks
        if phase == SwingPhase.BACKSWING:
            self._peak_pct_right = max(self._peak_pct_right, sample.pct_right)
        if phase == SwingPhase.IMPACT:
            self._pct_left_at_impact = sample.pct_left
        self._peak_force_bw = max(self._peak_force_bw, sample.force_bw)

    def feed_pose(self, phase: SwingPhase,
                  result: "object | None" = None,
                  spine_angle: float | None = None,
                  x_factor: float | None = None,
                  com_sway_mm: float | None = None) -> None:
        """Feed pose data. Called when a new pose frame is processed.

        If *result* (a GolfPoseResult) is provided, the scalar kwargs
        are extracted from it and a PoseAngleSnapshot is captured on
        the FIRST frame of ADDRESS / TRANSITION / IMPACT phases.

        Legacy scalar-kwarg call pattern still works for any caller
        that doesn't have a full result object.
        """
        if not self._collecting:
            return

        # Extract scalar values from result if provided
        if result is not None:
            if spine_angle is None:
                spine_angle = getattr(result, "spine_angle_deg", None)
            if x_factor is None:
                x_factor = getattr(result, "x_factor_deg", None)
            if com_sway_mm is None:
                com_sway_mm = getattr(result, "com_sway_mm", None)

            # Capture per-phase pose snapshot on the FIRST frame of each phase.
            # Use the collector's phase-tracking: if the field is still None,
            # this is the first frame in that phase since collection started.
            if phase == SwingPhase.ADDRESS and self._pose_at_address is None:
                self._pose_at_address = PoseAngleSnapshot.from_result(result)
            elif phase == SwingPhase.TRANSITION and self._pose_at_top is None:
                self._pose_at_top = PoseAngleSnapshot.from_result(result)
            elif phase == SwingPhase.IMPACT and self._pose_at_impact is None:
                self._pose_at_impact = PoseAngleSnapshot.from_result(result)

        # Legacy scalar tracking (kept for backward compatibility)
        if spine_angle is not None:
            if phase == SwingPhase.ADDRESS:
                self._spine_at_address = spine_angle
            elif phase == SwingPhase.IMPACT:
                self._spine_at_impact = spine_angle

        if x_factor is not None:
            if self._peak_x_factor is None or abs(x_factor) > abs(self._peak_x_factor):
                self._peak_x_factor = x_factor

        if com_sway_mm is not None:
            if self._com_sway_peak is None or abs(com_sway_mm) > abs(self._com_sway_peak):
                self._com_sway_peak = com_sway_mm

    def feed_nova(self, nova_values: dict) -> None:
        """Feed Nova launch monitor data when a shot is received."""
        self._nova_data = nova_values

    def set_bodyweight(self, kg: float | None) -> None:
        self._bodyweight_kg = kg

    def _start_collecting(self, timestamp: float) -> None:
        """Start collecting data for a new swing."""
        self._samples.clear()
        self._velocities.clear()
        self._torques.clear()
        self._phase_transitions.clear()
        self._compression = None
        self._spine_at_address = None
        self._spine_at_impact = None
        self._peak_x_factor = None
        self._com_sway_peak = None
        self._pose_at_address = None
        self._pose_at_top = None
        self._pose_at_impact = None
        self._peak_pct_right = 0.0
        self._pct_left_at_impact = None
        self._peak_force_bw = 0.0
        self._peak_cop_speed = 0.0
        self._peak_torque = 0.0
        self._nova_data.clear()
        self._collecting = True
        self._swing_start = timestamp

    def _finalize(self, end_time: float) -> None:
        """Build a SwingSnapshot and emit it."""
        self._collecting = False

        # Compute phase durations
        phase_times: dict[str, float] = {}
        for i, (ts, phase) in enumerate(self._phase_transitions):
            if i + 1 < len(self._phase_transitions):
                duration = self._phase_transitions[i + 1][0] - ts
                phase_times[phase.value] = duration

        snapshot = SwingSnapshot(
            cop_samples=list(self._samples),
            phase_transitions=list(self._phase_transitions),
            velocities=list(self._velocities),
            torques=list(self._torques),
            compression=self._compression,
            backswing_duration=phase_times.get("Backswing"),
            transition_duration=phase_times.get("Transition"),
            downswing_duration=phase_times.get("Downswing"),
            peak_pct_right_backswing=self._peak_pct_right if self._peak_pct_right > 0 else None,
            pct_left_at_impact=self._pct_left_at_impact,
            peak_force_bw=self._peak_force_bw if self._peak_force_bw > 0 else None,
            peak_cop_speed=self._peak_cop_speed if self._peak_cop_speed > 0 else None,
            peak_torque_nm=self._peak_torque if self._peak_torque > 0 else None,
            # Nova data
            ball_speed=self._nova_data.get("ball_speed"),
            ball_spin=self._nova_data.get("ball_spin"),
            ball_vla=self._nova_data.get("ball_vla"),
            ball_hla=self._nova_data.get("ball_hla"),
            ball_back_spin=self._nova_data.get("ball_back_spin"),
            ball_side_spin=self._nova_data.get("ball_side_spin"),
            club_speed=self._nova_data.get("club_speed"),
            club_path=self._nova_data.get("club_path"),
            club_face=self._nova_data.get("club_face"),
            club_aoa=self._nova_data.get("club_aoa"),
            smash_factor=self._nova_data.get("smash_factor"),
            # Pose data
            spine_angle_at_address=self._spine_at_address,
            spine_angle_at_impact=self._spine_at_impact,
            peak_x_factor=self._peak_x_factor,
            com_sway_mm_peak=self._com_sway_peak,
            # Per-phase pose snapshots (Bead 2)
            pose_at_address=self._pose_at_address,
            pose_at_top=self._pose_at_top,
            pose_at_impact=self._pose_at_impact,
            # Meta
            club=self.active_club,
            timestamp=self._swing_start,
            bodyweight_kg=self._bodyweight_kg,
        )

        self.swing_complete.emit(snapshot)
