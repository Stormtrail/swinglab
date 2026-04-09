"""Benchmark data store — loads and queries JSON benchmark files.

Uses Pydantic v2 for strict validation of benchmark JSON files.
A malformed file is logged and skipped at load time rather than
silently producing broken data that crashes later at graph-render.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


log = logging.getLogger("shanktuary.benchmarks")

BENCHMARKS_DIR = Path(__file__).parent / "data"


class BenchmarkStat(BaseModel):
    """A single benchmark statistic (mean ± std)."""

    model_config = ConfigDict(extra="ignore")

    mean: float
    std: float = 0.0


class ForcePlateBenchmark(BaseModel):
    """Benchmark stats for force plate metrics (club-independent)."""

    model_config = ConfigDict(extra="ignore")

    peak_pct_right_backswing: BenchmarkStat | None = None
    pct_left_at_impact: BenchmarkStat | None = None
    peak_force_bw: BenchmarkStat | None = None
    transition_duration_s: BenchmarkStat | None = None
    backswing_duration_s: BenchmarkStat | None = None
    downswing_duration_s: BenchmarkStat | None = None
    peak_cop_speed_mm_s: BenchmarkStat | None = None
    peak_torque_nm: BenchmarkStat | None = None


class ClubBenchmark(BaseModel):
    """Benchmark stats for one club."""

    model_config = ConfigDict(extra="ignore")

    club_speed_mph: BenchmarkStat | None = None
    ball_speed_mph: BenchmarkStat | None = None
    launch_angle_deg: BenchmarkStat | None = None
    spin_rpm: BenchmarkStat | None = None
    carry_yds: BenchmarkStat | None = None
    aoa_deg: BenchmarkStat | None = None
    smash_factor: BenchmarkStat | None = None


class HandicapGroup(BaseModel):
    """One amateur handicap group: a range and per-club benchmarks."""

    model_config = ConfigDict(extra="ignore")

    label: str
    handicap_range: tuple[int, int]
    clubs: dict[str, ClubBenchmark] = Field(default_factory=dict)
    force_plate: ForcePlateBenchmark | None = None
    pose_benchmarks: PoseBenchmarks | None = None


class PosePhaseBenchmark(BaseModel):
    """Per-metric pose benchmarks for one swing phase.

    All 19 metrics optional — populate only what literature supports.
    Metric keys match the Camera/Pose section of METRIC_REGISTRY.
    """

    model_config = ConfigDict(extra="ignore")

    hip_rotation: BenchmarkStat | None = None
    shoulder_rotation: BenchmarkStat | None = None
    x_factor: BenchmarkStat | None = None
    spine_angle: BenchmarkStat | None = None
    spine_vs_vertical: BenchmarkStat | None = None
    torso_forward_bend: BenchmarkStat | None = None
    torso_side_bend: BenchmarkStat | None = None
    pelvis_forward_bend: BenchmarkStat | None = None
    pelvis_side_bend: BenchmarkStat | None = None
    left_knee_flex: BenchmarkStat | None = None
    right_knee_flex: BenchmarkStat | None = None
    hip_hinge: BenchmarkStat | None = None
    left_arm_torso: BenchmarkStat | None = None
    right_arm_torso: BenchmarkStat | None = None
    left_elbow: BenchmarkStat | None = None
    right_elbow: BenchmarkStat | None = None
    left_wrist: BenchmarkStat | None = None
    right_wrist: BenchmarkStat | None = None
    com_sway: BenchmarkStat | None = None


class PoseBenchmarks(BaseModel):
    """Pose benchmarks keyed by swing phase (address / top / impact)."""

    model_config = ConfigDict(extra="ignore")

    address: PosePhaseBenchmark | None = None
    top: PosePhaseBenchmark | None = None
    impact: PosePhaseBenchmark | None = None


class TourBenchmarkFile(BaseModel):
    """Top-level schema for pga_tour.json / lpga_tour.json."""

    model_config = ConfigDict(extra="ignore")

    gender: Literal["male", "female"] = "male"
    level: Literal["professional"]
    label: str
    clubs: dict[str, ClubBenchmark]
    force_plate: ForcePlateBenchmark | None = None
    pose_benchmarks: PoseBenchmarks | None = None


class AmateurBenchmarkFile(BaseModel):
    """Top-level schema for amateur_male.json / amateur_female.json."""

    model_config = ConfigDict(extra="ignore")

    gender: Literal["male", "female"]
    level: Literal["amateur"]
    handicap_groups: dict[str, HandicapGroup]


class BenchmarkStore:
    """Loads benchmark JSON files and provides lookup by profile."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._dir = data_dir or BENCHMARKS_DIR
        self._tour: dict[str, dict[str, ClubBenchmark]] = {}
        self._amateur: dict[str, dict[str, dict[str, ClubBenchmark]]] = {}
        self._tour_labels: dict[str, str] = {}
        self._amateur_groups: dict[str, list[dict[str, Any]]] = {}
        self._tour_fp: dict[str, ForcePlateBenchmark] = {}
        self._amateur_fp: dict[str, dict[str, ForcePlateBenchmark]] = {}
        # Pose benchmarks (Bead 3)
        self._tour_pose: dict[str, PoseBenchmarks] = {}  # label -> PoseBenchmarks
        self._amateur_pose: dict[str, dict[str, PoseBenchmarks]] = {}  # gender -> group -> PoseBenchmarks
        self._loaded = False

    def load(self) -> None:
        """Load all benchmark files from data directory."""
        if self._loaded:
            return
        if not self._dir.is_dir():
            self._loaded = True
            return

        for path in sorted(self._dir.glob("*.json")):
            if path.name == "tpi_faults.json":
                continue
            try:
                raw = json.loads(path.read_text())
            except (json.JSONDecodeError, OSError) as e:
                log.error("benchmark: cannot read %s: %s", path.name, e)
                continue
            self._load_file(path.name, raw)
        self._loaded = True

    def _load_file(self, filename: str, raw: dict) -> None:
        level = raw.get("level")
        try:
            if level == "professional":
                tour_file = TourBenchmarkFile.model_validate(raw)
                self._tour[tour_file.label] = dict(tour_file.clubs)
                self._tour_labels[tour_file.label] = tour_file.gender
                if tour_file.force_plate is not None:
                    self._tour_fp[tour_file.label] = tour_file.force_plate
                if tour_file.pose_benchmarks is not None:
                    self._tour_pose[tour_file.label] = tour_file.pose_benchmarks
            elif level == "amateur":
                am_file = AmateurBenchmarkFile.model_validate(raw)
                gender = am_file.gender
                if gender not in self._amateur:
                    self._amateur[gender] = {}
                    self._amateur_groups[gender] = []
                    self._amateur_fp[gender] = {}
                    self._amateur_pose[gender] = {}
                for _key, group in am_file.handicap_groups.items():
                    self._amateur[gender][group.label] = dict(group.clubs)
                    self._amateur_groups[gender].append({
                        "label": group.label,
                        "range": list(group.handicap_range),
                    })
                    if group.force_plate is not None:
                        self._amateur_fp[gender][group.label] = group.force_plate
                    if group.pose_benchmarks is not None:
                        self._amateur_pose[gender][group.label] = group.pose_benchmarks
            else:
                log.warning("benchmark %s: unknown level %r, skipping", filename, level)
        except ValidationError as e:
            log.error("benchmark %s: validation failed, skipping: %s", filename, e)

    def get_tour_benchmark(self, tour: str, club: str) -> ClubBenchmark | None:
        """Get tour benchmark for a specific club.

        tour: "PGA Tour" or "LPGA Tour"
        club: "driver", "7_iron", etc.
        """
        self.load()
        tour_data = self._tour.get(tour)
        if tour_data is None:
            return None
        return tour_data.get(club)

    def get_amateur_benchmark(self, gender: str, handicap: int,
                              club: str) -> tuple[str, ClubBenchmark | None]:
        """Get the closest amateur benchmark for a handicap and club.

        Returns (group_label, benchmark) or ("", None) if not found.
        """
        self.load()
        groups = self._amateur_groups.get(gender, [])
        best_label = ""
        best_dist = 999

        for group_info in groups:
            lo, hi = group_info["range"]
            mid = (lo + hi) / 2
            dist = abs(handicap - mid)
            if lo <= handicap <= hi:
                best_label = group_info["label"]
                break
            if dist < best_dist:
                best_dist = dist
                best_label = group_info["label"]

        if not best_label:
            return "", None

        gender_data = self._amateur.get(gender, {})
        group_data = gender_data.get(best_label, {})
        return best_label, group_data.get(club)

    def get_comparison_benchmark(self, gender: str, handicap: int,
                                 club: str) -> tuple[str, ClubBenchmark | None]:
        """Get the most appropriate benchmark — amateur if available, else tour."""
        label, bm = self.get_amateur_benchmark(gender, handicap, club)
        if bm is not None:
            return label, bm
        tour = "LPGA Tour" if gender == "female" else "PGA Tour"
        bm = self.get_tour_benchmark(tour, club)
        return tour, bm

    def get_force_plate_benchmark(self, gender: str = "male",
                                  handicap: int | None = None) -> tuple[str, ForcePlateBenchmark | None]:
        """Get the best force plate benchmark for the given profile.

        If handicap is provided, tries amateur data first, then falls
        back to tour.  If handicap is None, returns tour data directly.
        """
        self.load()

        if handicap is not None:
            groups = self._amateur_groups.get(gender, [])
            best_label = ""
            best_dist = 999
            for group_info in groups:
                lo, hi = group_info["range"]
                mid = (lo + hi) / 2
                if lo <= handicap <= hi:
                    best_label = group_info["label"]
                    break
                dist = abs(handicap - mid)
                if dist < best_dist:
                    best_dist = dist
                    best_label = group_info["label"]
            if best_label:
                fp = self._amateur_fp.get(gender, {}).get(best_label)
                if fp is not None:
                    return best_label, fp

        tour = "LPGA Tour" if gender == "female" else "PGA Tour"
        fp = self._tour_fp.get(tour)
        return tour, fp

    def get_pose_benchmark(self, gender: str, handicap: int | None,
                           phase: str, metric: str) -> tuple[str, "BenchmarkStat | None"]:
        """Get a pose benchmark stat for (phase, metric) with amateur→tour fallback.

        Args:
            gender: "male" or "female"
            handicap: player handicap; if None, skip amateur lookup
            phase: "address", "top", or "impact"
            metric: registry key like "x_factor", "hip_hinge", "left_knee_flex"

        Returns:
            (group_label, BenchmarkStat) or ("", None) if not found.
        """
        self.load()

        def _extract(pb: "PoseBenchmarks | None") -> "BenchmarkStat | None":
            if pb is None:
                return None
            phase_bm = getattr(pb, phase, None)
            if phase_bm is None:
                return None
            return getattr(phase_bm, metric, None)

        # Try amateur first if handicap given
        if handicap is not None:
            groups = self._amateur_groups.get(gender, [])
            best_label = ""
            best_dist = 999
            for group_info in groups:
                lo, hi = group_info["range"]
                mid = (lo + hi) / 2
                if lo <= handicap <= hi:
                    best_label = group_info["label"]
                    break
                dist = abs(handicap - mid)
                if dist < best_dist:
                    best_dist = dist
                    best_label = group_info["label"]
            if best_label:
                pb = self._amateur_pose.get(gender, {}).get(best_label)
                stat = _extract(pb)
                if stat is not None:
                    return best_label, stat

        # Fall back to tour
        tour = "LPGA Tour" if gender == "female" else "PGA Tour"
        pb = self._tour_pose.get(tour)
        stat = _extract(pb)
        if stat is not None:
            return tour, stat

        return "", None

    @property
    def available_tours(self) -> list[str]:
        self.load()
        return list(self._tour.keys())
