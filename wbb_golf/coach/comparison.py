"""Benchmark comparison — compares swing data against reference groups."""

from __future__ import annotations

import math

from .data_types import SwingSnapshot, BenchmarkComparison
from .benchmarks import BenchmarkStore, ClubBenchmark, ForcePlateBenchmark, BenchmarkStat


def _rate(value: float, stat: BenchmarkStat) -> tuple[float | None, str]:
    """Compute percentile estimate and rating from a normal distribution."""
    if stat.std <= 0:
        return None, "average"
    z = (value - stat.mean) / stat.std
    # Approximate percentile from z-score using error function
    percentile = 50.0 * (1.0 + math.erf(z / math.sqrt(2.0)))
    if percentile >= 90:
        rating = "elite"
    elif percentile >= 65:
        rating = "above"
    elif percentile >= 35:
        rating = "average"
    else:
        rating = "below"
    return round(percentile, 1), rating


def _compare_stat(metric: str, label: str, value: float | None,
                  stat: BenchmarkStat | None,
                  group: str) -> BenchmarkComparison | None:
    if value is None or stat is None:
        return None
    percentile, rating = _rate(value, stat)
    return BenchmarkComparison(
        metric=metric,
        label=label,
        value=value,
        benchmark_mean=stat.mean,
        benchmark_group=group,
        percentile=percentile,
        rating=rating,
    )


class BenchmarkComparer:
    """Compares a SwingSnapshot against benchmark data."""

    def __init__(self, store: BenchmarkStore) -> None:
        self._store = store

    def compare(self, snapshot: SwingSnapshot,
                gender: str = "male",
                handicap: int = 15) -> list[BenchmarkComparison]:
        """Generate benchmark comparisons for a swing snapshot."""
        club = snapshot.club or "driver"
        group_label, bm = self._store.get_comparison_benchmark(gender, handicap, club)
        if bm is None:
            return []

        results: list[BenchmarkComparison] = []

        comparisons = [
            ("club_speed", "Club Speed (mph)", snapshot.club_speed, bm.club_speed_mph),
            ("ball_speed", "Ball Speed (mph)", snapshot.ball_speed, bm.ball_speed_mph),
            ("launch_angle", "Launch Angle", snapshot.ball_vla, bm.launch_angle_deg),
            ("spin_rate", "Spin Rate (rpm)", snapshot.ball_spin, bm.spin_rpm),
            ("smash_factor", "Smash Factor", snapshot.smash_factor, bm.smash_factor),
        ]

        for metric, label, value, stat in comparisons:
            comp = _compare_stat(metric, label, value, stat, group_label)
            if comp is not None:
                results.append(comp)

        # Force plate comparisons
        fp_label, fp_bm = self._store.get_force_plate_benchmark(gender, handicap)
        if fp_bm is not None:
            fp_comparisons = [
                ("peak_trail_weight", "Trail Weight (backswing)",
                 snapshot.peak_pct_right_backswing, fp_bm.peak_pct_right_backswing),
                ("lead_weight_impact", "Lead Weight (impact)",
                 snapshot.pct_left_at_impact, fp_bm.pct_left_at_impact),
                ("peak_force", "Peak Force (BW)",
                 snapshot.peak_force_bw, fp_bm.peak_force_bw),
                ("transition_time", "Transition Time (s)",
                 snapshot.transition_duration, fp_bm.transition_duration_s),
                ("peak_cop_speed", "CoP Speed (mm/s)",
                 snapshot.peak_cop_speed, fp_bm.peak_cop_speed_mm_s),
                ("peak_torque", "Peak Torque (Nm)",
                 snapshot.peak_torque_nm, fp_bm.peak_torque_nm),
            ]
            for metric, label, value, stat in fp_comparisons:
                comp = _compare_stat(metric, label, value, stat, fp_label)
                if comp is not None:
                    results.append(comp)

        return results
