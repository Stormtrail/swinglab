"""Centralized theme system with persistence and change notification.

Supports named themes (dark, light, masters) with a palette registry.
"""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QPalette


class ThemeMode(Enum):
    DARK = "dark"
    LIGHT = "light"
    MASTERS = "masters"
    STUDIO = "studio"


DARK_PALETTE: dict[str, str] = {
    "window_bg": "#1a1a2e",
    "panel_bg": "#252540",
    "surface": "#2a2a4a",
    "border": "#3a3a5c",
    "border_hover": "#555",
    "splitter": "#333",
    "splitter_hover": "#555",
    "text": "#ffffff",
    "text_secondary": "#aaaaaa",
    "text_muted": "#a3a3b2",
    "text_placeholder": "#a3a3b2",
    "button_bg": "#3a3a5c",
    "button_hover": "#4a4a6c",
    "button_active": "#4a4a6c",
    "input_bg": "#2a2a4a",
    "sidebar_bg": "#1e1e3a",
    "toolbar_bg": "#1a1a2e",
    "brand_color": "#7070a0",
    "accent": "#5a5a8c",
    "plot_bg": "#000000",
    "plot_fg": "#ffffff",
    "plot_grid": "#333333",
    "canvas_bg": "#000000",
    "dialog_bg": "#1e1e3a",
    "scrollbar_bg": "#2a2a4a",
    "scrollbar_handle": "#5a5a8c",
}

LIGHT_PALETTE: dict[str, str] = {
    "window_bg": "#f0f0f5",
    "panel_bg": "#ffffff",
    "surface": "#e8e8f0",
    "border": "#c0c0d0",
    "border_hover": "#a0a0b0",
    "splitter": "#d0d0d8",
    "splitter_hover": "#b0b0c0",
    "text": "#1a1a2e",
    "text_secondary": "#555566",
    "text_muted": "#606070",
    "text_placeholder": "#666677",
    "button_bg": "#d8d8e8",
    "button_hover": "#c8c8dc",
    "button_active": "#b8b8d0",
    "input_bg": "#ffffff",
    "sidebar_bg": "#e8e8f0",
    "toolbar_bg": "#f0f0f5",
    "brand_color": "#5a5a8c",
    "accent": "#7070a0",
    "plot_bg": "#ffffff",
    "plot_fg": "#1a1a2e",
    "plot_grid": "#d0d0d8",
    "canvas_bg": "#e0e0e8",
    "dialog_bg": "#f0f0f5",
    "scrollbar_bg": "#e0e0e8",
    "scrollbar_handle": "#b0b0c8",
}

# Augusta National-inspired palette — deep greens with gold/yellow accents.
MASTERS_PALETTE: dict[str, str] = {
    "window_bg": "#0b2618",
    "panel_bg": "#0f3322",
    "surface": "#14402b",
    "border": "#1e6b42",
    "border_hover": "#28865a",
    "splitter": "#1a5538",
    "splitter_hover": "#28865a",
    "text": "#fff8e1",
    "text_secondary": "#c8d8b0",
    "text_muted": "#8aaa78",
    "text_placeholder": "#6e8e5e",
    "button_bg": "#1a5538",
    "button_hover": "#237048",
    "button_active": "#2a8855",
    "input_bg": "#0f3322",
    "sidebar_bg": "#0a2015",
    "toolbar_bg": "#0b2618",
    "brand_color": "#ffc72c",
    "accent": "#ffd54f",
    "plot_bg": "#061a0f",
    "plot_fg": "#fff8e1",
    "plot_grid": "#1a5538",
    "canvas_bg": "#061a0f",
    "dialog_bg": "#0e2e1e",
    "scrollbar_bg": "#0f3322",
    "scrollbar_handle": "#1e6b42",
}

# Optional modern slate palette; classic themes remain untouched.
STUDIO_PALETTE = {
    **DARK_PALETTE,
    "window_bg": "#111820", "panel_bg": "#18232e", "surface": "#223344",
    "border": "#3e5263", "border_hover": "#7995aa", "text": "#f4f7fb",
    "text_secondary": "#c5d4e0", "text_muted": "#b4c3d0",
    "text_placeholder": "#b4c3d0", "button_bg": "#294355",
    "button_hover": "#395c70", "button_active": "#3d6075",
    "input_bg": "#182b38", "sidebar_bg": "#18232e", "toolbar_bg": "#111820",
    "brand_color": "#8ed9df", "accent": "#8ed9df", "plot_bg": "#101923",
    "plot_fg": "#f4f7fb", "plot_grid": "#3b5366", "canvas_bg": "#101923",
    "dialog_bg": "#18232e", "scrollbar_bg": "#18232e", "scrollbar_handle": "#527a92",
}

_PALETTES: dict[ThemeMode, dict[str, str]] = {
    ThemeMode.DARK: DARK_PALETTE,
    ThemeMode.LIGHT: LIGHT_PALETTE,
    ThemeMode.MASTERS: MASTERS_PALETTE,
    ThemeMode.STUDIO: STUDIO_PALETTE,
}

# Display labels for the theme selector UI.
THEME_LABELS: dict[ThemeMode, str] = {
    ThemeMode.DARK: "Dark",
    ThemeMode.LIGHT: "Light",
    ThemeMode.MASTERS: "Masters",
    ThemeMode.STUDIO: "Studio",
}

_CONFIG_DIR = Path.home() / ".config" / "shanktuary"
_CONFIG_FILE = _CONFIG_DIR / "theme.json"

_current_mode: ThemeMode = ThemeMode.DARK


class ThemeNotifier(QObject):
    """Singleton QObject that emits theme_changed when the mode switches."""
    theme_changed = Signal()


_notifier: ThemeNotifier | None = None


def get_notifier() -> ThemeNotifier:
    """Return the module-level ThemeNotifier singleton."""
    global _notifier
    if _notifier is None:
        _notifier = ThemeNotifier()
    return _notifier


def current_mode() -> ThemeMode:
    return _current_mode


def current_theme() -> dict[str, str]:
    return _PALETTES[_current_mode]


def available_themes() -> list[ThemeMode]:
    """Return all registered theme modes in display order."""
    return [ThemeMode.DARK, ThemeMode.LIGHT, ThemeMode.MASTERS, ThemeMode.STUDIO]


def set_mode(mode: ThemeMode) -> None:
    global _current_mode
    if mode == _current_mode:
        return
    _current_mode = mode
    _save()
    get_notifier().theme_changed.emit()


def contrast_ratio(foreground: str, background: str) -> float:
    def luminance(color):
        channels = QColor(color).getRgbF()[:3]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
        return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
    a, b = sorted((luminance(foreground), luminance(background)))
    return (b + 0.05) / (a + 0.05)


def readable_color(color: str, background: str, minimum: float = 4.5) -> str:
    """Adjust semantic text colors toward the higher-contrast endpoint."""
    if not QColor(color).isValid():
        return current_theme()["text"]
    if contrast_ratio(color, background) >= minimum:
        return color
    endpoint = "#000000" if contrast_ratio("#000000", background) >= contrast_ratio("#ffffff", background) else "#ffffff"
    start = QColor(color).getRgb()[:3]
    end = QColor(endpoint).getRgb()[:3]
    for step in range(1, 21):
        weight = step / 20
        adjusted = QColor(*(round(a + (b-a)*weight) for a,b in zip(start, end))).name()
        if contrast_ratio(adjusted, background) >= minimum:
            return adjusted
    return endpoint


def widget_palette() -> QPalette:
    """Theme native Qt controls that do not supply their own stylesheet."""
    t = current_theme()
    palette = QPalette()
    role = QPalette.ColorRole
    for key, color in (
        (role.Window, t["window_bg"]), (role.WindowText, t["text"]),
        (role.Base, t["input_bg"]), (role.AlternateBase, t["surface"]),
        (role.Text, t["text"]), (role.Button, t["button_bg"]),
        (role.ButtonText, t["text"]), (role.ToolTipBase, t["surface"]),
        (role.ToolTipText, t["text"]), (role.PlaceholderText, t["text_placeholder"]),
        (role.Highlight, t["button_active"]),
        (role.HighlightedText, readable_color(t["text"], t["button_active"])),
    ):
        palette.setColor(key, QColor(color))
    for key in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, key, QColor(t["text_muted"]))
    return palette


def toggle() -> None:
    modes = available_themes()
    idx = modes.index(_current_mode)
    set_mode(modes[(idx + 1) % len(modes)])


def _save() -> None:
    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        _CONFIG_FILE.write_text(
            json.dumps({"mode": _current_mode.value}), encoding="utf-8"
        )
    except OSError:
        pass


def _load() -> None:
    global _current_mode
    try:
        data = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
        mode_str = data.get("mode", "dark")
        _current_mode = ThemeMode(mode_str)
    except (OSError, json.JSONDecodeError, ValueError, KeyError):
        _current_mode = ThemeMode.DARK


# Load persisted preference on import
_load()
