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


class TestPoseBenchmarks:
    """Tests for Bead 3 pose benchmark schema, storage, lookup, and comparison."""

    def test_pose_phase_benchmark_model_validates(self):
        from wbb_golf.coach.benchmarks import PosePhaseBenchmark
        pb = PosePhaseBenchmark.model_validate({
            "x_factor": {"mean": 51.0, "std": 8.0},
            "hip_hinge": {"mean": 40.0, "std": 5.0},
        })
        assert pb.x_factor.mean == 51.0
        assert pb.x_factor.std == 8.0
        assert pb.hip_hinge.mean == 40.0
        assert pb.left_knee_flex is None  # unset

    def test_pose_benchmarks_model_validates(self):
        from wbb_golf.coach.benchmarks import PoseBenchmarks
        pb = PoseBenchmarks.model_validate({
            "address": {"hip_hinge": {"mean": 40.0, "std": 5.0}},
            "top": {"x_factor": {"mean": 51.0, "std": 8.0}},
            "impact": None,
        })
        assert pb.address.hip_hinge.mean == 40.0
        assert pb.top.x_factor.mean == 51.0
        assert pb.impact is None

    def test_todo_key_ignored(self):
        """The _TODO pseudo-comment in the JSON must be silently dropped."""
        from wbb_golf.coach.benchmarks import PoseBenchmarks
        pb = PoseBenchmarks.model_validate({
            "_TODO": "populate from literature",
            "address": None,
            "top": None,
            "impact": None,
        })
        assert pb.address is None

    def test_tour_benchmark_file_accepts_pose_benchmarks(self):
        from wbb_golf.coach.benchmarks import TourBenchmarkFile
        tbf = TourBenchmarkFile.model_validate({
            "gender": "male",
            "level": "professional",
            "label": "Test Tour",
            "clubs": {"driver": {"club_speed_mph": {"mean": 110.0}}},
            "pose_benchmarks": {
                "top": {"x_factor": {"mean": 51.0, "std": 8.0}},
            },
        })
        assert tbf.pose_benchmarks is not None
        assert tbf.pose_benchmarks.top.x_factor.mean == 51.0

    def test_handicap_group_accepts_pose_benchmarks(self):
        from wbb_golf.coach.benchmarks import HandicapGroup
        g = HandicapGroup.model_validate({
            "label": "5 HCP Male",
            "handicap_range": [1, 7],
            "clubs": {},
            "pose_benchmarks": {
                "address": {"hip_hinge": {"mean": 38.0, "std": 5.0}},
            },
        })
        assert g.pose_benchmarks.address.hip_hinge.mean == 38.0

    def test_get_pose_benchmark_unpopulated_metric_returns_none(self):
        """left_arm_torso is intentionally not populated (no reliable literature)."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        label, stat = store.get_pose_benchmark("male", 10, "top", "left_arm_torso")
        assert label == ""
        assert stat is None

    def test_get_pose_benchmark_with_populated_data(self, tmp_path):
        """Populate a fake benchmark JSON and verify the lookup finds it."""
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore

        populated = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "PGA Tour",
            "clubs": {"driver": {"club_speed_mph": {"mean": 110.0}}},
            "pose_benchmarks": {
                "top": {
                    "x_factor": {"mean": 51.0, "std": 8.0},
                    "hip_hinge": {"mean": 38.0, "std": 4.0},
                },
            },
        }
        (tmp_path / "test_tour.json").write_text(json.dumps(populated))

        store = BenchmarkStore(data_dir=tmp_path)
        store.load()

        label, stat = store.get_pose_benchmark("male", None, "top", "x_factor")
        assert label == "PGA Tour"
        assert stat is not None
        assert stat.mean == 51.0

    def test_compare_pose_returns_empty_when_no_snapshots(self):
        """BenchmarkComparer._compare_pose returns [] when snapshot has no pose data."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        from wbb_golf.coach.comparison import BenchmarkComparer
        from wbb_golf.coach.data_types import SwingSnapshot

        store = BenchmarkStore()
        comparer = BenchmarkComparer(store)
        snapshot = SwingSnapshot()
        result = comparer._compare_pose(snapshot, "male", 10)
        assert result == []

    def test_compare_pose_returns_comparisons_with_populated_data(self, tmp_path):
        """Full integration: populated JSON + snapshot → comparisons produced."""
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore
        from wbb_golf.coach.comparison import BenchmarkComparer
        from wbb_golf.coach.data_types import SwingSnapshot, PoseAngleSnapshot

        populated = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "PGA Tour",
            "clubs": {"driver": {"club_speed_mph": {"mean": 110.0}}},
            "pose_benchmarks": {
                "top": {
                    "x_factor": {"mean": 51.0, "std": 8.0},
                },
                "address": {
                    "hip_hinge": {"mean": 40.0, "std": 5.0},
                },
            },
        }
        (tmp_path / "test_tour.json").write_text(json.dumps(populated))

        store = BenchmarkStore(data_dir=tmp_path)
        comparer = BenchmarkComparer(store)

        snapshot = SwingSnapshot()
        snapshot.pose_at_top = PoseAngleSnapshot(x_factor_deg=55.0)
        snapshot.pose_at_address = PoseAngleSnapshot(hip_hinge_deg=42.0)

        results = comparer._compare_pose(snapshot, "male", None)
        assert len(results) == 2
        metrics = {c.metric for c in results}
        assert "x_factor_at_top" in metrics
        assert "hip_hinge_at_address" in metrics

    def test_compare_pose_skips_missing_values(self, tmp_path):
        """Snapshot with no value for a given metric is skipped."""
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore
        from wbb_golf.coach.comparison import BenchmarkComparer
        from wbb_golf.coach.data_types import SwingSnapshot, PoseAngleSnapshot

        populated = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "PGA Tour",
            "clubs": {"driver": {"club_speed_mph": {"mean": 110.0}}},
            "pose_benchmarks": {
                "top": {
                    "x_factor": {"mean": 51.0, "std": 8.0},
                    "hip_hinge": {"mean": 38.0, "std": 4.0},
                },
            },
        }
        (tmp_path / "test_tour.json").write_text(json.dumps(populated))
        store = BenchmarkStore(data_dir=tmp_path)
        comparer = BenchmarkComparer(store)

        snapshot = SwingSnapshot()
        snapshot.pose_at_top = PoseAngleSnapshot(x_factor_deg=55.0)
        # hip_hinge_deg not set → should be skipped

        results = comparer._compare_pose(snapshot, "male", None)
        metrics = {c.metric for c in results}
        assert "x_factor_at_top" in metrics
        assert "hip_hinge_at_top" not in metrics

    def test_pga_pose_benchmark_populated_with_real_data(self):
        """After Bead 3.5, PGA tour pose_benchmarks has real values."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        label, stat = store.get_pose_benchmark("male", None, "top", "x_factor")
        assert label == "PGA Tour"
        assert stat is not None
        assert 40.0 <= stat.mean <= 50.0  # sanity: PGA X-factor at top is ~45°
        assert stat.std > 0

    def test_amateur_pose_benchmark_has_skill_gradient(self):
        """Higher handicaps should have lower or equal X-factor values."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        _, scratch_stat = store.get_pose_benchmark("male", 0, "top", "x_factor")
        _, high_hcp_stat = store.get_pose_benchmark("male", 20, "top", "x_factor")
        assert scratch_stat is not None
        assert high_hcp_stat is not None
        # Scratch should have >= X-factor compared to 20 HCP
        assert scratch_stat.mean >= high_hcp_stat.mean
        # Std should widen for higher handicaps
        assert high_hcp_stat.std >= scratch_stat.std

    def test_compare_pose_produces_results_with_real_benchmark_data(self):
        """Integration: real shipped benchmarks + fake snapshot → comparisons list."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        from wbb_golf.coach.comparison import BenchmarkComparer
        from wbb_golf.coach.data_types import SwingSnapshot, PoseAngleSnapshot

        store = BenchmarkStore()
        comparer = BenchmarkComparer(store)

        snapshot = SwingSnapshot()
        snapshot.pose_at_top = PoseAngleSnapshot(x_factor_deg=48.0)
        snapshot.pose_at_address = PoseAngleSnapshot(
            spine_angle_vs_vertical_deg=46.0,
            hip_hinge_deg=141.0,
            left_knee_flex_deg=163.0,
            right_knee_flex_deg=164.0,
        )
        snapshot.pose_at_impact = PoseAngleSnapshot(spine_angle_vs_vertical_deg=43.0)

        results = comparer._compare_pose(snapshot, "male", None)
        # Expect at least 5 comparisons: x_factor@top, spine@address,
        # hip_hinge@address, l_knee@address, r_knee@address, spine@impact
        assert len(results) >= 5
        metrics = {c.metric for c in results}
        assert "x_factor_at_top" in metrics
        assert "spine_vs_vertical_at_address" in metrics
        assert "hip_hinge_at_address" in metrics
        assert "left_knee_flex_at_address" in metrics
        assert "spine_vs_vertical_at_impact" in metrics
