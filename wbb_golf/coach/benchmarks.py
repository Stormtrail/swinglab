"""Benchmark data store — loads and queries JSON benchmark files."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


BENCHMARKS_DIR = Path(__file__).parent / "data"


@dataclass
class BenchmarkStat:
    """A single benchmark statistic."""
    mean: float
    std: float = 0.0


@dataclass
class ForcePlateBenchmark:
    """Benchmark stats for force plate metrics (club-independent)."""
    peak_pct_right_backswing: BenchmarkStat | None = None
    pct_left_at_impact: BenchmarkStat | None = None
    peak_force_bw: BenchmarkStat | None = None
    transition_duration_s: BenchmarkStat | None = None
    backswing_duration_s: BenchmarkStat | None = None
    downswing_duration_s: BenchmarkStat | None = None
    peak_cop_speed_mm_s: BenchmarkStat | None = None
    peak_torque_nm: BenchmarkStat | None = None


@dataclass
class ClubBenchmark:
    """Benchmark stats for one club."""
    club_speed_mph: BenchmarkStat | None = None
    ball_speed_mph: BenchmarkStat | None = None
    launch_angle_deg: BenchmarkStat | None = None
    spin_rpm: BenchmarkStat | None = None
    carry_yds: BenchmarkStat | None = None
    aoa_deg: BenchmarkStat | None = None
    smash_factor: BenchmarkStat | None = None


def _parse_stat(data: dict | None) -> BenchmarkStat | None:
    if data is None:
        return None
    return BenchmarkStat(mean=data["mean"], std=data.get("std", 0.0))


def _parse_force_plate(data: dict | None) -> ForcePlateBenchmark | None:
    if data is None:
        return None
    return ForcePlateBenchmark(
        peak_pct_right_backswing=_parse_stat(data.get("peak_pct_right_backswing")),
        pct_left_at_impact=_parse_stat(data.get("pct_left_at_impact")),
        peak_force_bw=_parse_stat(data.get("peak_force_bw")),
        transition_duration_s=_parse_stat(data.get("transition_duration_s")),
        backswing_duration_s=_parse_stat(data.get("backswing_duration_s")),
        downswing_duration_s=_parse_stat(data.get("downswing_duration_s")),
        peak_cop_speed_mm_s=_parse_stat(data.get("peak_cop_speed_mm_s")),
        peak_torque_nm=_parse_stat(data.get("peak_torque_nm")),
    )


def _parse_club(data: dict) -> ClubBenchmark:
    return ClubBenchmark(
        club_speed_mph=_parse_stat(data.get("club_speed_mph")),
        ball_speed_mph=_parse_stat(data.get("ball_speed_mph")),
        launch_angle_deg=_parse_stat(data.get("launch_angle_deg")),
        spin_rpm=_parse_stat(data.get("spin_rpm")),
        carry_yds=_parse_stat(data.get("carry_yds")),
        aoa_deg=_parse_stat(data.get("aoa_deg")),
        smash_factor=_parse_stat(data.get("smash_factor")),
    )


class BenchmarkStore:
    """Loads benchmark JSON files and provides lookup by profile."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._dir = data_dir or BENCHMARKS_DIR
        self._tour: dict[str, dict[str, ClubBenchmark]] = {}  # label -> club -> benchmark
        self._amateur: dict[str, dict[str, dict[str, ClubBenchmark]]] = {}  # gender -> group -> club -> benchmark
        self._tour_labels: dict[str, str] = {}  # label -> gender
        self._amateur_groups: dict[str, list[dict[str, Any]]] = {}  # gender -> list of group info
        self._tour_fp: dict[str, ForcePlateBenchmark] = {}  # label -> force plate benchmark
        self._amateur_fp: dict[str, dict[str, ForcePlateBenchmark]] = {}  # gender -> group -> fp benchmark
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
                data = json.loads(path.read_text())
            except (json.JSONDecodeError, OSError):
                continue
            self._load_file(data)
        self._loaded = True

    def _load_file(self, data: dict) -> None:
        gender = data.get("gender", "male")
        level = data.get("level", "")
        label = data.get("label", "")

        if level == "professional" and "clubs" in data:
            clubs = {}
            for club_name, club_data in data["clubs"].items():
                clubs[club_name] = _parse_club(club_data)
            self._tour[label] = clubs
            self._tour_labels[label] = gender
            fp = _parse_force_plate(data.get("force_plate"))
            if fp is not None:
                self._tour_fp[label] = fp

        elif level == "amateur" and "handicap_groups" in data:
            if gender not in self._amateur:
                self._amateur[gender] = {}
                self._amateur_groups[gender] = []
                self._amateur_fp[gender] = {}
            for group_key, group_data in data["handicap_groups"].items():
                group_label = group_data.get("label", group_key)
                hcp_range = group_data.get("handicap_range", [0, 36])
                clubs = {}
                for club_name, club_data in group_data.get("clubs", {}).items():
                    clubs[club_name] = _parse_club(club_data)
                self._amateur[gender][group_label] = clubs
                self._amateur_groups[gender].append({
                    "label": group_label,
                    "range": hcp_range,
                })
                fp = _parse_force_plate(group_data.get("force_plate"))
                if fp is not None:
                    self._amateur_fp[gender][group_label] = fp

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
        # Fall back to tour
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
            # Find matching amateur group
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

        # Fall back to tour
        tour = "LPGA Tour" if gender == "female" else "PGA Tour"
        fp = self._tour_fp.get(tour)
        return tour, fp

    @property
    def available_tours(self) -> list[str]:
        self.load()
        return list(self._tour.keys())
