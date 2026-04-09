# Overlay Metrics in Configure Dialog — Design + Plan (Bead 1.1)

**Date:** 2026-04-09
**Status:** Approved (self-approved — user AFK, blanket permission)
**Depends on:** Bead 1 (`8573eec`) — configurable overlay plumbing in place

## Goal

Let users choose which pose metrics appear on the video overlay via the existing "Configure Tiles" dialog. No hand-editing of `settings.json`.

## Discovery

- The dialog `ConfigureTilesDialog` in `wbb_golf/ui/configure_tiles_dialog.py` is ~188 LOC, clean dual-list UI (Available / Active with add/remove/up/down arrows).
- Only ONE caller: `wbb_golf/ui/key_metrics_bar.py:189` in `_open_configure_dialog()`.
- `CameraTabWidget.refresh_overlay_config()` already exists (added in Bead 1) — it re-reads settings and calls `self.update()` to repaint. We just need to invoke it after the user saves.

## Design

### 1. Add a tab structure to `ConfigureTilesDialog`

Wrap the existing dual-list body (Available / center buttons / Active) into a helper that can be instantiated twice — once for tiles, once for overlay. Present them as two tabs in a `QTabWidget`:

- **Tab 1: "Key Metrics Bar"** — all 4 categories (Force Plate / Nova Ball / Nova Club / Camera/Pose), same behavior as today
- **Tab 2: "Video Overlay"** — filtered to Camera/Pose only (the `_draw_angles` helper can only resolve Camera/Pose keys via `_POSE_METRIC_ATTR`)

The existing dual-list code is lifted into a small inner class `_DualListPane(QWidget)` that encapsulates one list pair. The dialog instantiates it twice with different filter criteria.

Window title changes from "Configure Tiles" to **"Configure Display"**.

### 2. New constructor signature

```python
def __init__(self, current_tile_keys: list[str],
             current_overlay_keys: list[str] | None = None,
             parent=None):
```

`current_overlay_keys` is optional with `None` default. If `None`, the overlay tab shows whatever's in the default list from `AppSettings`.

### 3. New accessor

```python
def selected_overlay_keys(self) -> list[str]:
    """Return the user's chosen video overlay metric keys."""
    return list(self._overlay_pane.selected_keys())
```

Existing `selected_keys()` stays — returns the tile keys. Backward compat preserved for the sole caller.

### 4. Update `key_metrics_bar._open_configure_dialog()`

```python
def _open_configure_dialog(self) -> None:
    from .configure_tiles_dialog import ConfigureTilesDialog
    from .settings_config import load_settings, save_settings

    settings = load_settings()
    current_overlay = settings.get("overlay_pose_metrics", [])

    dlg = ConfigureTilesDialog(
        self._tile_keys,
        current_overlay_keys=current_overlay,
        parent=self,
    )
    if dlg.exec() == ConfigureTilesDialog.Accepted:
        # Save tile keys via the existing tile_config file
        new_tile_keys = dlg.selected_keys()
        self.rebuild(new_tile_keys)
        save_tile_config(new_tile_keys)

        # Save overlay keys to AppSettings
        new_overlay_keys = dlg.selected_overlay_keys()
        settings = load_settings()
        settings["overlay_pose_metrics"] = new_overlay_keys
        save_settings(settings)

        # Live-refresh all camera tabs that have refresh_overlay_config()
        from PySide6.QtWidgets import QApplication
        for widget in QApplication.allWidgets():
            if hasattr(widget, "refresh_overlay_config"):
                widget.refresh_overlay_config()
```

The duck-typed `QApplication.allWidgets()` walk is intentional — it avoids adding a signal-based broadcast just for this one concern. Only `CameraTabWidget` instances have `refresh_overlay_config()`, so the filter is correct.

### 5. Reset behavior

Existing "Reset Defaults" button resets tiles to `DEFAULT_TILES`. New behavior: reset only the **currently-active tab**. If the user is on the Tiles tab and clicks Reset, tile list resets. If they're on the Overlay tab, the overlay list resets to the 4-key default (`hip_rotation`, `shoulder_rotation`, `x_factor`, `torso_forward_bend`).

### 6. Filter logic for the Overlay tab

In the Overlay tab's `_DualListPane._populate()`, filter `METRIC_REGISTRY` to only entries where `md.category == "Camera/Pose"`. Headers for other categories are skipped entirely. This prevents users from picking metrics that won't render (Force Plate keys etc. have no entry in `_POSE_METRIC_ATTR`, so they'd be silently dropped at draw time — confusing).

## File changes

1. `wbb_golf/ui/configure_tiles_dialog.py` — restructure into tabs + add `_DualListPane` helper + new accessor
2. `wbb_golf/ui/key_metrics_bar.py` — pass overlay keys in/out of dialog, save, refresh
3. `tests/test_configure_tiles_dialog.py` — new test file with a handful of logic tests (no Qt event loop — just instantiate the dialog without showing and exercise the accessors)

3 files, one phase.

## Backups

- `wbb_golf/ui/configure_tiles_dialog.py.bak.<ts>`
- `wbb_golf/ui/key_metrics_bar.py.bak.<ts>`

## Testing

Qt dialog tests are tricky but we can instantiate `ConfigureTilesDialog` without showing it and call accessors. `tests/test_configure_tiles_dialog.py`:

- `test_dialog_returns_tile_keys_unchanged` — construct with tile keys, no modification, `selected_keys()` returns same list
- `test_dialog_returns_overlay_keys_unchanged` — same for overlay
- `test_overlay_defaults_when_not_passed` — construct with `current_overlay_keys=None`, `selected_overlay_keys()` returns the empty list (or the default — TBD which behavior we ship; I'll decide during implementation)
- `test_dialog_accepts_tile_keys_from_all_categories` — tiles list includes Force Plate, Nova, Camera/Pose (basic smoke)
- `test_overlay_tab_only_shows_camera_pose_metrics` — inspect the overlay pane's available list, verify it contains no Force Plate keys

Qt `QApplication` is needed for widget construction. Use `pytest-qt` fixture if available, otherwise create/reuse `QApplication` inline:

```python
import sys
from PySide6.QtWidgets import QApplication

@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app
```

If `pytest-qt` is already a dev dependency, use its fixture directly.

## Risks

1. **Qt test environment** — if pytest doesn't have a display server configured, dialog tests can fail with "couldn't connect to display". Mitigation: use `QT_QPA_PLATFORM=offscreen` env var or tolerate skipping dialog construction tests in CI. Logic tests (accessor return values) don't need rendering, just the QApplication singleton.

2. **`QApplication.allWidgets()` is slow on large widget trees** — but it's only invoked on dialog accept (rare), so performance is fine.

3. **Existing tile tests** — the existing tile-save flow via `key_metrics_bar._open_configure_dialog()` needs to remain working. Verify by checking the tile-save path still runs unchanged.

4. **Dialog width** — adding a tab bar will slightly increase the dialog's minimum size. Bump `setMinimumSize` from (520, 400) to (560, 440) to accommodate.

## Out of scope

- Adding signals for other UI components to react to overlay changes (duck-typed widget walk is sufficient)
- Making the reset button reset both tabs at once (current-tab-only is clearer)
- Keyboard shortcuts / drag-and-drop reordering
- Per-camera overlay lists (all cameras share the same overlay list)

## Implementation plan

One task (one subagent dispatch):
1. Backup 2 files
2. Rewrite `configure_tiles_dialog.py` with tabs + `_DualListPane` helper
3. Update `key_metrics_bar._open_configure_dialog()`
4. Add `tests/test_configure_tiles_dialog.py`
5. Run test suite, verify green
6. Commit

Then merge + push.
