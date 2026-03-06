"""Tests for the metric registry: integrity, formatting, and color logic."""

import pytest

from wbb_golf.ui.metric_registry import METRIC_REGISTRY, MetricDef, ALL_CATEGORIES
from wbb_golf.ui.tile_config import DEFAULT_TILES


class TestRegistryIntegrity:
    def test_all_default_tiles_exist(self):
        for key in DEFAULT_TILES:
            assert key in METRIC_REGISTRY, f"Default tile {key!r} missing from registry"

    def test_all_keys_unique(self):
        keys = list(METRIC_REGISTRY.keys())
        assert len(keys) == len(set(keys))

    def test_all_categories_valid(self):
        for md in METRIC_REGISTRY.values():
            assert md.category in ALL_CATEGORIES, (
                f"{md.key} has unknown category {md.category!r}"
            )

    def test_key_matches_dict_key(self):
        for key, md in METRIC_REGISTRY.items():
            assert key == md.key

    def test_registry_not_empty(self):
        assert len(METRIC_REGISTRY) >= 35


class TestFormatNone:
    """Every format_fn must return '--' when given None."""

    @pytest.mark.parametrize("key", list(METRIC_REGISTRY.keys()))
    def test_format_none(self, key):
        md = METRIC_REGISTRY[key]
        assert md.format_fn(None) == "--"


class TestColorNone:
    """Every color_fn must return the theme text color when given None."""

    @pytest.mark.parametrize("key", list(METRIC_REGISTRY.keys()))
    def test_color_none(self, key):
        from wbb_golf.ui import theme
        md = METRIC_REGISTRY[key]
        assert md.color_fn(None) == theme.current_theme()["text"]


class TestFormatValues:
    def test_total_kg(self):
        assert METRIC_REGISTRY["total_kg"].format_fn(75.3) == "75.3"

    def test_balance_lr_tuple(self):
        assert METRIC_REGISTRY["balance_lr"].format_fn((48.2, 51.8)) == "48/51"

    def test_balance_lr_none_tuple(self):
        assert METRIC_REGISTRY["balance_lr"].format_fn(None) == "--"

    def test_phase_string(self):
        assert METRIC_REGISTRY["phase"].format_fn("Backswing") == "Backswing"

    def test_cop_speed(self):
        assert METRIC_REGISTRY["cop_speed"].format_fn(142.7) == "143"

    def test_torque_positive(self):
        assert METRIC_REGISTRY["torque_nm"].format_fn(3.45) == "+3.5"

    def test_torque_negative(self):
        assert METRIC_REGISTRY["torque_nm"].format_fn(-12.8) == "-12.8"

    def test_compression_suffix(self):
        assert METRIC_REGISTRY["compression"].format_fn(1.35) == "1.35x"

    def test_ball_speed(self):
        assert METRIC_REGISTRY["ball_speed"].format_fn(165) == "165"

    def test_smash_factor(self):
        assert METRIC_REGISTRY["smash_factor"].format_fn(1.48) == "1.48"

    def test_hip_rotation_degree(self):
        result = METRIC_REGISTRY["hip_rotation"].format_fn(45.6)
        assert result == "46\u00b0"

    def test_comp_angle_degree(self):
        result = METRIC_REGISTRY["comp_angle"].format_fn(90)
        assert result == "90\u00b0"

    def test_com_sway_suffix(self):
        result = METRIC_REGISTRY["com_sway"].format_fn(12.3)
        assert result == "12mm"


class TestColorThresholds:
    def test_cop_speed_green(self):
        assert METRIC_REGISTRY["cop_speed"].color_fn(50) == "#00cc66"

    def test_cop_speed_yellow(self):
        assert METRIC_REGISTRY["cop_speed"].color_fn(200) == "#cccc00"

    def test_cop_speed_red(self):
        assert METRIC_REGISTRY["cop_speed"].color_fn(400) == "#cc3333"

    def test_torque_green(self):
        assert METRIC_REGISTRY["torque_nm"].color_fn(3) == "#00cc66"

    def test_torque_negative_yellow(self):
        assert METRIC_REGISTRY["torque_nm"].color_fn(-10) == "#cccc00"

    def test_torque_red(self):
        assert METRIC_REGISTRY["torque_nm"].color_fn(20) == "#cc3333"

    def test_compression_green(self):
        assert METRIC_REGISTRY["compression"].color_fn(1.1) == "#00cc66"

    def test_compression_yellow(self):
        assert METRIC_REGISTRY["compression"].color_fn(1.3) == "#cccc00"

    def test_compression_red(self):
        assert METRIC_REGISTRY["compression"].color_fn(1.6) == "#cc3333"

    def test_phase_always_green(self):
        assert METRIC_REGISTRY["phase"].color_fn("Backswing") == "#00cc66"

    def test_ball_speed_always_blue(self):
        assert METRIC_REGISTRY["ball_speed"].color_fn(160) == "#66aaff"

    def test_club_speed_always_red(self):
        assert METRIC_REGISTRY["club_speed"].color_fn(100) == "#ff6666"

    def test_hip_rotation_always_purple(self):
        assert METRIC_REGISTRY["hip_rotation"].color_fn(30) == "#cc66ff"
