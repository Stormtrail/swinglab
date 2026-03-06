"""Centralized light/dark theme system with persistence and change notification."""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path

from PyQt5.QtCore import QObject, pyqtSignal


class ThemeMode(Enum):
    DARK = "dark"
    LIGHT = "light"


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
    "text_muted": "#888888",
    "text_placeholder": "#808080",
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
    "text_muted": "#888899",
    "text_placeholder": "#999999",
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

_CONFIG_DIR = Path.home() / ".config" / "shanktuary"
_CONFIG_FILE = _CONFIG_DIR / "theme.json"

_current_mode: ThemeMode = ThemeMode.DARK


class ThemeNotifier(QObject):
    """Singleton QObject that emits theme_changed when the mode switches."""
    theme_changed = pyqtSignal()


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
    return DARK_PALETTE if _current_mode == ThemeMode.DARK else LIGHT_PALETTE


def set_mode(mode: ThemeMode) -> None:
    global _current_mode
    if mode == _current_mode:
        return
    _current_mode = mode
    _save()
    get_notifier().theme_changed.emit()


def toggle() -> None:
    new = ThemeMode.LIGHT if _current_mode == ThemeMode.DARK else ThemeMode.DARK
    set_mode(new)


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
