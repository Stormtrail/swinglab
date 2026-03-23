"""Tests for the theme module: palettes, toggle, persistence, defaults."""

import json

import pytest

from wbb_golf.ui import theme
from wbb_golf.ui.theme import (
    ThemeMode, DARK_PALETTE, LIGHT_PALETTE, MASTERS_PALETTE,
    current_mode, current_theme, set_mode, toggle, get_notifier,
    available_themes, THEME_LABELS,
)


ALL_PALETTES = {
    "DARK": DARK_PALETTE,
    "LIGHT": LIGHT_PALETTE,
    "MASTERS": MASTERS_PALETTE,
}


def _reset_to_dark():
    """Force dark mode without saving."""
    theme._current_mode = ThemeMode.DARK


@pytest.fixture(autouse=True)
def _reset_theme():
    """Ensure each test starts in dark mode and restores after."""
    _reset_to_dark()
    yield
    _reset_to_dark()


class TestPaletteCompleteness:
    """All palettes must have the same set of keys."""

    def test_same_keys(self):
        keys = set(DARK_PALETTE.keys())
        for name, palette in ALL_PALETTES.items():
            assert set(palette.keys()) == keys, f"{name} keys mismatch"

    def test_all_values_are_strings(self):
        for name, palette in ALL_PALETTES.items():
            for key, val in palette.items():
                assert isinstance(val, str), f"{name}[{key}] is not str"

    def test_all_values_start_with_hash(self):
        for name, palette in ALL_PALETTES.items():
            for key, val in palette.items():
                assert val.startswith("#"), f"{name}[{key}]={val} missing #"

    def test_minimum_roles(self):
        required = {
            "window_bg", "panel_bg", "surface", "border", "text",
            "button_bg", "plot_bg", "plot_fg", "canvas_bg",
        }
        for name, palette in ALL_PALETTES.items():
            assert required.issubset(palette.keys()), f"{name} missing roles"


class TestAvailableThemes:

    def test_returns_all_modes(self):
        modes = available_themes()
        assert ThemeMode.DARK in modes
        assert ThemeMode.LIGHT in modes
        assert ThemeMode.MASTERS in modes

    def test_all_modes_have_labels(self):
        for mode in available_themes():
            assert mode in THEME_LABELS


class TestDefaultMode:

    def test_default_is_dark(self):
        assert current_mode() == ThemeMode.DARK

    def test_default_theme_returns_dark(self):
        assert current_theme() is DARK_PALETTE


class TestToggle:

    def test_toggle_cycles_through_all_themes(self):
        modes = available_themes()
        for expected in modes[1:] + [modes[0]]:
            toggle()
            assert current_mode() == expected

    def test_toggle_full_cycle_returns_to_start(self):
        for _ in available_themes():
            toggle()
        assert current_mode() == ThemeMode.DARK


class TestSetMode:

    def test_set_light(self):
        set_mode(ThemeMode.LIGHT)
        assert current_mode() == ThemeMode.LIGHT

    def test_set_masters(self):
        set_mode(ThemeMode.MASTERS)
        assert current_mode() == ThemeMode.MASTERS
        assert current_theme() is MASTERS_PALETTE

    def test_set_same_mode_is_noop(self):
        """Setting the same mode should not emit signal."""
        emitted = []
        get_notifier().theme_changed.connect(lambda: emitted.append(1))
        set_mode(ThemeMode.DARK)  # already dark
        assert len(emitted) == 0

    def test_set_different_mode_emits_signal(self):
        emitted = []
        get_notifier().theme_changed.connect(lambda: emitted.append(1))
        set_mode(ThemeMode.LIGHT)
        assert len(emitted) == 1


class TestPersistence:

    def test_save_and_load(self, tmp_path, monkeypatch):
        config_file = tmp_path / "theme.json"
        monkeypatch.setattr(theme, "_CONFIG_DIR", tmp_path)
        monkeypatch.setattr(theme, "_CONFIG_FILE", config_file)

        set_mode(ThemeMode.LIGHT)

        assert config_file.exists()
        data = json.loads(config_file.read_text())
        assert data["mode"] == "light"

        # Simulate fresh load
        theme._current_mode = ThemeMode.DARK
        theme._load()
        assert current_mode() == ThemeMode.LIGHT

    def test_save_and_load_masters(self, tmp_path, monkeypatch):
        config_file = tmp_path / "theme.json"
        monkeypatch.setattr(theme, "_CONFIG_DIR", tmp_path)
        monkeypatch.setattr(theme, "_CONFIG_FILE", config_file)

        set_mode(ThemeMode.MASTERS)

        data = json.loads(config_file.read_text())
        assert data["mode"] == "masters"

        theme._current_mode = ThemeMode.DARK
        theme._load()
        assert current_mode() == ThemeMode.MASTERS

    def test_load_missing_file_defaults_dark(self, tmp_path, monkeypatch):
        monkeypatch.setattr(theme, "_CONFIG_FILE", tmp_path / "nonexistent.json")
        theme._load()
        assert current_mode() == ThemeMode.DARK

    def test_load_corrupt_file_defaults_dark(self, tmp_path, monkeypatch):
        bad_file = tmp_path / "theme.json"
        bad_file.write_text("not json!!!")
        monkeypatch.setattr(theme, "_CONFIG_FILE", bad_file)
        theme._load()
        assert current_mode() == ThemeMode.DARK


class TestNotifier:

    def test_singleton(self):
        n1 = get_notifier()
        n2 = get_notifier()
        assert n1 is n2
