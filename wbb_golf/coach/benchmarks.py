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

        elif level == "amateur" and "handicap_groups" in data:
            if gender not in self._amateur:
                self._amateur[gender] = {}
                self._amateur_groups[gender] = []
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

    @property
    def available_tours(self) -> list[str]:
        self.load()
        return list(self._tour.keys())
