"""Tests for benchmark data loading and comparison."""

import pytest

from wbb_golf.coach.benchmarks import BenchmarkStore
from wbb_golf.coach.comparison import BenchmarkComparer
from wbb_golf.coach.data_types import SwingSnapshot


class TestBenchmarkStore:
    def setup_method(self):
        self.store = BenchmarkStore()
        self.store.load()

    def test_loads_pga_tour(self):
        assert "PGA Tour" in self.store.available_tours

    def test_loads_lpga_tour(self):
        assert "LPGA Tour" in self.store.available_tours

    def test_pga_driver_benchmark(self):
        bm = self.store.get_tour_benchmark("PGA Tour", "driver")
        assert bm is not None
        assert bm.club_speed_mph is not None
        assert bm.club_speed_mph.mean == pytest.approx(114.3)

    def test_lpga_driver_benchmark(self):
        bm = self.store.get_tour_benchmark("LPGA Tour", "driver")
        assert bm is not None
        assert bm.club_speed_mph.mean == pytest.approx(94.0)

    def test_amateur_male_scratch(self):
        label, bm = self.store.get_amateur_benchmark("male", 0, "driver")
        assert bm is not None
        assert "Scratch" in label
        assert bm.club_speed_mph.mean == pytest.approx(110.0)

    def test_amateur_male_15hcp(self):
        label, bm = self.store.get_amateur_benchmark("male", 15, "driver")
        assert bm is not None
        assert "15" in label

    def test_amateur_female_scratch(self):
        label, bm = self.store.get_amateur_benchmark("female", 0, "driver")
        assert bm is not None
        assert bm.club_speed_mph.mean == pytest.approx(90.0)

    def test_comparison_benchmark_amateur(self):
        label, bm = self.store.get_comparison_benchmark("male", 10, "driver")
        assert bm is not None
        assert "10" in label

    def test_comparison_benchmark_fallback_to_tour(self):
        # Request a club that amateurs don't have data for
        label, bm = self.store.get_comparison_benchmark("male", 10, "7_iron")
        assert bm is not None
        assert "PGA" in label

    def test_nonexistent_tour(self):
        bm = self.store.get_tour_benchmark("Korn Ferry", "driver")
        assert bm is None


class TestBenchmarkComparer:
    def test_compare_with_launch_data(self):
        store = BenchmarkStore()
        store.load()
        comparer = BenchmarkComparer(store)

        snap = SwingSnapshot(
            club="driver",
            club_speed=110.0,
            ball_speed=161.0,
            ball_vla=12.0,
            ball_spin=2900.0,
            smash_factor=1.46,
        )

        results = comparer.compare(snap, gender="male", handicap=0)
        assert len(results) == 5

        # Scratch golfer with these numbers should be roughly average
        for comp in results:
            assert comp.value is not None
            assert comp.benchmark_mean > 0

    def test_compare_without_launch_data(self):
        store = BenchmarkStore()
        store.load()
        comparer = BenchmarkComparer(store)

        snap = SwingSnapshot(club="driver")
        results = comparer.compare(snap, gender="male", handicap=15)
        assert len(results) == 0  # No launch data = no comparisons

    def test_ratings_make_sense(self):
        store = BenchmarkStore()
        store.load()
        comparer = BenchmarkComparer(store)

        # PGA-level speed/ball numbers as a 20 HCP should be rated highly
        snap = SwingSnapshot(
            club="driver",
            club_speed=114.0,
            ball_speed=170.0,
            ball_vla=14.0,
            ball_spin=3700.0,
            smash_factor=1.49,
        )

        results = comparer.compare(snap, gender="male", handicap=20)
        # Club speed and ball speed should definitely be above/elite
        speed_comps = [c for c in results if c.metric in ("club_speed", "ball_speed")]
        for comp in speed_comps:
            assert comp.rating in ("above", "elite")


class TestBenchmarkValidation:
    """Tests for pydantic-based benchmark file validation."""

    def test_benchmark_stat_model_constructs_from_kwargs(self):
        from wbb_golf.coach.benchmarks import BenchmarkStat
        s = BenchmarkStat(mean=100.0, std=5.0)
        assert s.mean == 100.0
        assert s.std == 5.0

    def test_benchmark_stat_std_defaults_to_zero(self):
        from wbb_golf.coach.benchmarks import BenchmarkStat
        s = BenchmarkStat(mean=50.0)
        assert s.std == 0.0

    def test_tour_benchmark_file_validates(self):
        from wbb_golf.coach.benchmarks import TourBenchmarkFile
        f = TourBenchmarkFile.model_validate({
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "Test Tour",
            "clubs": {
                "driver": {
                    "club_speed_mph": {"mean": 110.0, "std": 4.0},
                },
            },
            "force_plate": {
                "peak_force_bw": {"mean": 1.4, "std": 0.1},
            },
        })
        assert f.label == "Test Tour"
        assert f.clubs["driver"].club_speed_mph.mean == 110.0
        assert f.force_plate.peak_force_bw.mean == 1.4

    def test_amateur_benchmark_file_validates(self):
        from wbb_golf.coach.benchmarks import AmateurBenchmarkFile
        f = AmateurBenchmarkFile.model_validate({
            "source": "test",
            "gender": "male",
            "level": "amateur",
            "handicap_groups": {
                "scratch": {
                    "handicap_range": [0, 0],
                    "label": "Scratch Male",
                    "clubs": {
                        "driver": {
                            "club_speed_mph": {"mean": 110.0, "std": 5.0},
                        },
                    },
                    "force_plate": {
                        "peak_force_bw": {"mean": 1.3, "std": 0.15},
                    },
                },
            },
        })
        group = f.handicap_groups["scratch"]
        assert group.label == "Scratch Male"
        assert group.handicap_range == (0, 0)
        assert group.clubs["driver"].club_speed_mph.mean == 110.0

    def test_malformed_stat_rejects_file(self, tmp_path, monkeypatch):
        """A benchmark file with a malformed stat should be skipped with a log."""
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore

        bad_data = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "Bad Tour",
            "clubs": {
                "driver": {
                    "club_speed_mph": {"std": 4.0},  # missing "mean"
                },
            },
        }
        bad_file = tmp_path / "bad_tour.json"
        bad_file.write_text(json.dumps(bad_data))

        store = BenchmarkStore(data_dir=tmp_path)
        store.load()
        # File should be skipped — "Bad Tour" not loaded
        assert "Bad Tour" not in store.available_tours

    def test_missing_clubs_key_on_tour_file_is_skipped(self, tmp_path):
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore

        bad_data = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "No Clubs Tour",
            # "clubs" key missing
        }
        bad_file = tmp_path / "no_clubs.json"
        bad_file.write_text(json.dumps(bad_data))

        store = BenchmarkStore(data_dir=tmp_path)
        store.load()
        assert "No Clubs Tour" not in store.available_tours

    def test_existing_real_pga_file_still_loads(self):
        """Regression: the shipped pga_tour.json must validate cleanly."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        assert "PGA Tour" in store.available_tours
        bm = store.get_tour_benchmark("PGA Tour", "driver")
        assert bm is not None
        assert bm.club_speed_mph.mean == pytest.approx(114.3)

    def test_existing_real_amateur_file_still_loads(self):
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        label, bm = store.get_amateur_benchmark("male", 5, "driver")
        assert bm is not None
        assert bm.club_speed_mph is not None
