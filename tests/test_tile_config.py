"""Tests for tile config persistence (JSON round-trip, corruption fallback)."""

import json

import pytest

from wbb_golf.ui.tile_config import load_tile_config, save_tile_config, DEFAULT_TILES, CONFIG_FILE


@pytest.fixture(autouse=True)
def _clean_config(tmp_path, monkeypatch):
    """Redirect CONFIG_DIR/CONFIG_FILE to tmp_path for isolation."""
    cfg_dir = tmp_path / "shanktuary"
    cfg_file = cfg_dir / "tile_config.json"
    monkeypatch.setattr("wbb_golf.ui.tile_config.CONFIG_DIR", cfg_dir)
    monkeypatch.setattr("wbb_golf.ui.tile_config.CONFIG_FILE", cfg_file)
    yield cfg_file


class TestLoadDefaults:
    def test_returns_defaults_when_no_file(self):
        result = load_tile_config()
        assert result == DEFAULT_TILES

    def test_returns_copy_not_reference(self):
        a = load_tile_config()
        b = load_tile_config()
        assert a == b
        a.append("extra")
        assert a != load_tile_config()


class TestRoundTrip:
    def test_save_then_load(self, _clean_config):
        keys = ["cop_speed", "ball_speed", "club_speed"]
        save_tile_config(keys)
        assert load_tile_config() == keys

    def test_preserves_order(self, _clean_config):
        keys = ["club_speed", "ball_speed", "cop_speed"]
        save_tile_config(keys)
        assert load_tile_config() == keys

    def test_empty_list(self, _clean_config):
        save_tile_config([])
        assert load_tile_config() == []


class TestCorruptionFallback:
    def test_invalid_json(self, _clean_config):
        cfg_file = _clean_config
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        cfg_file.write_text("not json at all {{{", encoding="utf-8")
        assert load_tile_config() == DEFAULT_TILES

    def test_non_list_json(self, _clean_config):
        cfg_file = _clean_config
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        cfg_file.write_text('{"key": "value"}', encoding="utf-8")
        assert load_tile_config() == DEFAULT_TILES

    def test_list_of_non_strings(self, _clean_config):
        cfg_file = _clean_config
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        cfg_file.write_text('[1, 2, 3]', encoding="utf-8")
        assert load_tile_config() == DEFAULT_TILES
