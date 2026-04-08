"""Tests for configurable pose overlay (Bead 1)."""

from __future__ import annotations

import pytest


def test_default_overlay_list_has_four_metrics():
    from wbb_golf.ui.settings_config import AppSettings
    s = AppSettings()
    assert s.overlay_pose_metrics == [
        "hip_rotation",
        "shoulder_rotation",
        "x_factor",
        "torso_forward_bend",
    ]


def test_default_overlay_keys_all_exist_in_registry():
    from wbb_golf.ui.settings_config import AppSettings
    from wbb_golf.ui.metric_registry import METRIC_REGISTRY
    s = AppSettings()
    for key in s.overlay_pose_metrics:
        assert key in METRIC_REGISTRY, f"{key} missing from METRIC_REGISTRY"


def test_registry_has_elbow_and_wrist_entries():
    from wbb_golf.ui.metric_registry import METRIC_REGISTRY
    for key in ("left_elbow", "right_elbow", "left_wrist", "right_wrist"):
        assert key in METRIC_REGISTRY, f"{key} missing from METRIC_REGISTRY"
        md = METRIC_REGISTRY[key]
        assert md.category == "Camera/Pose"


def test_pose_metric_attr_map_covers_all_camera_pose_registry_keys():
    """Every Camera/Pose registry key must have a mapping in _POSE_METRIC_ATTR."""
    from wbb_golf.ui.camera_tab import _POSE_METRIC_ATTR
    from wbb_golf.ui.metric_registry import METRIC_REGISTRY
    camera_pose_keys = {
        k for k, md in METRIC_REGISTRY.items()
        if md.category == "Camera/Pose"
    }
    missing = camera_pose_keys - set(_POSE_METRIC_ATTR.keys())
    assert not missing, f"Missing mappings in _POSE_METRIC_ATTR: {missing}"


def test_pose_metric_value_returns_none_for_unknown_key():
    from wbb_golf.ui.camera_tab import _pose_metric_value

    class FakeResult:
        hip_rotation_deg = 10.0

    assert _pose_metric_value(FakeResult(), "bogus_key") is None


def test_pose_metric_value_returns_none_when_attribute_is_none():
    from wbb_golf.ui.camera_tab import _pose_metric_value

    class FakeResult:
        left_elbow_angle_deg = None

    assert _pose_metric_value(FakeResult(), "left_elbow") is None


def test_pose_metric_value_returns_float_for_valid_key():
    from wbb_golf.ui.camera_tab import _pose_metric_value

    class FakeResult:
        x_factor_deg = 42.5

    assert _pose_metric_value(FakeResult(), "x_factor") == 42.5


def test_pose_metric_value_handles_com_sway_special_attr():
    """com_sway maps to com_sway_mm, not com_sway_deg — regression check."""
    from wbb_golf.ui.camera_tab import _pose_metric_value

    class FakeResult:
        com_sway_mm = 15.0

    assert _pose_metric_value(FakeResult(), "com_sway") == 15.0


def test_overlay_list_accepts_unknown_keys_in_settings_file(tmp_path, monkeypatch):
    """User can add future-metric keys to settings.json without breaking load."""
    import json
    from wbb_golf.ui import settings_config

    config_dir = tmp_path / "shanktuary"
    config_file = config_dir / "settings.json"
    monkeypatch.setattr(settings_config, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(settings_config, "CONFIG_FILE", config_file)

    config_dir.mkdir(parents=True, exist_ok=True)
    config_file.write_text(json.dumps({
        "overlay_pose_metrics": ["x_factor", "future_metric_not_yet_defined"],
    }))
    result = settings_config.load_settings()
    assert "future_metric_not_yet_defined" in result["overlay_pose_metrics"]
