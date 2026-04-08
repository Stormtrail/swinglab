"""Tests for AppSettings pydantic model and load/save behavior."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def tmp_config(tmp_path, monkeypatch):
    """Point settings_config at a temp directory for each test."""
    from wbb_golf.ui import settings_config
    config_dir = tmp_path / "shanktuary"
    config_file = config_dir / "settings.json"
    monkeypatch.setattr(settings_config, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(settings_config, "CONFIG_FILE", config_file)
    return config_file


def test_load_missing_file_returns_defaults(tmp_config):
    from wbb_golf.ui.settings_config import load_settings
    result = load_settings()
    assert result["board_orientation"] == "landscape"
    assert result["audio_threshold"] == 0.25
    assert result["benchmark_handicap"] == 15
    assert result["first_launch_done"] is False


def test_load_corrupt_json_returns_defaults(tmp_config):
    from wbb_golf.ui.settings_config import load_settings
    tmp_config.parent.mkdir(parents=True, exist_ok=True)
    tmp_config.write_text("{not valid json")
    result = load_settings()
    assert result["board_orientation"] == "landscape"


def test_save_and_load_roundtrip(tmp_config):
    from wbb_golf.ui.settings_config import load_settings, save_settings
    save_settings({
        "board_orientation": "portrait",
        "audio_threshold": 0.5,
        "benchmark_handicap": 8,
    })
    result = load_settings()
    assert result["board_orientation"] == "portrait"
    assert result["audio_threshold"] == 0.5
    assert result["benchmark_handicap"] == 8


def test_unknown_top_level_keys_preserved(tmp_config):
    """Future-version keys must round-trip so downgrades don't nuke them."""
    from wbb_golf.ui.settings_config import load_settings, save_settings
    tmp_config.parent.mkdir(parents=True, exist_ok=True)
    tmp_config.write_text(json.dumps({
        "board_orientation": "landscape",
        "future_feature_enabled": True,
        "some_other_new_key": "value",
    }))
    result = load_settings()
    assert result.get("future_feature_enabled") is True
    assert result.get("some_other_new_key") == "value"
    # Round-trip: save and reload, unknown keys must still be there
    save_settings(result)
    result2 = load_settings()
    assert result2.get("future_feature_enabled") is True


def test_bad_typed_field_dropped_and_defaulted(tmp_config):
    """A single bad field must not blow away the rest of the file."""
    from wbb_golf.ui.settings_config import load_settings
    tmp_config.parent.mkdir(parents=True, exist_ok=True)
    tmp_config.write_text(json.dumps({
        "board_orientation": "portrait",
        "audio_threshold": "not a number",  # bad type
        "benchmark_handicap": 12,
    }))
    result = load_settings()
    # bad field falls back to default
    assert result["audio_threshold"] == 0.25
    # other fields survive
    assert result["board_orientation"] == "portrait"
    assert result["benchmark_handicap"] == 12


def test_camera_settings_nested_model(tmp_config):
    from wbb_golf.ui.settings_config import (
        save_camera_settings,
        get_camera_settings,
    )
    save_camera_settings("Camera 0", width=1920, height=1080, fps=30.0, rotation=90)
    result = get_camera_settings("Camera 0")
    assert result == {"width": 1920, "height": 1080, "fps": 30.0, "rotation": 90}


def test_camera_settings_missing_returns_none(tmp_config):
    from wbb_golf.ui.settings_config import get_camera_settings
    assert get_camera_settings("Nonexistent Camera") is None


def test_spatial_calibration_passthrough(tmp_config):
    from wbb_golf.ui.settings_config import (
        save_spatial_calibration,
        get_spatial_calibration,
    )
    payload = {"pixels_per_meter": 512.3, "reference": "shaft"}
    save_spatial_calibration("Camera 0", payload)
    assert get_spatial_calibration("Camera 0") == payload


def test_camera_settings_with_extra_nested_key_is_preserved(tmp_config):
    """Extra keys inside CameraSettings are allowed (ignore policy)."""
    from wbb_golf.ui.settings_config import load_settings
    tmp_config.parent.mkdir(parents=True, exist_ok=True)
    tmp_config.write_text(json.dumps({
        "camera_settings": {
            "Camera 0": {
                "width": 1280,
                "height": 720,
                "fps": 60.0,
                "rotation": 0,
                "future_field": "whatever",
            },
        },
    }))
    result = load_settings()
    cam = result["camera_settings"]["Camera 0"]
    assert cam["width"] == 1280
    assert cam["fps"] == 60.0


def test_legacy_defaults_still_applied(tmp_config):
    """An existing partial file gets defaults filled in for missing fields."""
    from wbb_golf.ui.settings_config import load_settings
    tmp_config.parent.mkdir(parents=True, exist_ok=True)
    tmp_config.write_text(json.dumps({"board_orientation": "portrait"}))
    result = load_settings()
    assert result["board_orientation"] == "portrait"
    assert result["audio_threshold"] == 0.25  # default
    assert result["first_launch_done"] is False  # default
