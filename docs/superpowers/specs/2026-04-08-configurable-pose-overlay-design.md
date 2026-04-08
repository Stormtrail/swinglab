# Configurable Pose Overlay — Design

**Date:** 2026-04-08
**Status:** Approved (self-approved — user AFK, blanket permission granted)
**Target version:** v0.5.42

## Goal

Replace the hardcoded 11-line pose angle text block in the video overlay with a registry-driven, user-configurable list. Solve the "overlay is too crowded" problem by letting users pick which pose metrics appear on the video, leaning on the existing `KeyMetricsBar` and dashboard tiles for the rest.

## Background

`wbb_golf/ui/camera_tab.py::_draw_angles()` (lines 522–566) renders 11 hardcoded text lines in the top-left corner of each camera view: hip/shoulder/x-factor/torso/pelvis/com/elbows/wrists. Users have reported the overlay is hard to read. Meanwhile, the app already has:

- `KeyMetricsBar` (`wbb_golf/ui/key_metrics_bar.py`) — a configurable horizontal bar of metrics driven by `METRIC_REGISTRY`.
- `dashboard_container.py` — tileable panels.
- `METRIC_REGISTRY` — a clean central registry of metric definitions with format strings and colors.

The on-video overlay is the only place that bypasses the registry. This spec fixes that.

## Non-goals

- No new pose angles (that's Bead 1.5).
- No phase-aware snapshotting (Bead 2).
- No pose benchmarks or comparison UI (Bead 3).
- No changes to `KeyMetricsBar`, dashboard tiles, or OBS draggable overlay — they already work.
- No configure-overlay dialog in this bead. Users edit `settings.json` directly to change the list. A GUI for this can come as a follow-up bead once the plumbing is proven.

## Design

### 1. New settings field

Add `overlay_pose_metrics: list[str]` to `AppSettings` in `wbb_golf/ui/settings_config.py`:

```python
overlay_pose_metrics: list[str] = Field(default_factory=lambda: [
    "hip_rotation",
    "shoulder_rotation",
    "x_factor",
    "torso_forward_bend",
])
```

Four defaults picked to tell a coherent story: the two rotations that make X-factor meaningful, X-factor itself, and the primary posture angle. Users upgrading from an older version get these four by default (pydantic lenient loader fills the missing key). This is effectively a silent "upgrade = declutter" on first launch after install. Users who want the previous dense display can add more keys to their config file.

Pydantic validates the field is `list[str]`. Individual invalid keys (typos, removed metrics) are NOT rejected at load time — they're filtered out at display time inside `_draw_angles()`. This means the settings file can survive across versions that add/remove metrics without blowing up.

### 2. Register elbow and wrist angles

The current `_draw_angles()` hardcodes four extra lines for left/right elbow and left/right wrist angles by reading `result.left_elbow_angle_deg` etc. directly. These attributes exist on `GolfPoseResult` but have no `MetricDef` entry. If we don't register them, users can't add them to `overlay_pose_metrics` — a regression.

Add four entries to `metric_registry.py` in the Camera/Pose section:

```python
MetricDef("left_elbow", "L Elbow", "Camera/Pose",
          _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
MetricDef("right_elbow", "R Elbow", "Camera/Pose",
          _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
MetricDef("left_wrist", "L Wrist", "Camera/Pose",
          _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
MetricDef("right_wrist", "R Wrist", "Camera/Pose",
          _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
```

This has zero cost for users who don't use them (registry entries are cheap). It unlocks them for `KeyMetricsBar` and dashboard tiles too, not just the overlay — a small side benefit.

### 3. Rewrite `_draw_angles()`

Replace the hardcoded line list with a registry-driven loop.

**New module-level constant** at the top of `camera_tab.py` (or imported from a small helper file, TBD in writing-plans):

```python
# Maps metric_registry keys to GolfPoseResult attributes.
# Kept here because it's a UI-layer concern — the pose model
# doesn't know about the registry.
_POSE_METRIC_ATTR = {
    "hip_rotation": "hip_rotation_deg",
    "shoulder_rotation": "shoulder_rotation_deg",
    "x_factor": "x_factor_deg",
    "spine_angle": "spine_angle_deg",
    "torso_forward_bend": "torso_forward_bend_deg",
    "torso_side_bend": "torso_side_bend_deg",
    "pelvis_forward_bend": "pelvis_forward_bend_deg",
    "pelvis_side_bend": "pelvis_side_bend_deg",
    "com_sway": "com_sway_mm",
    "left_elbow": "left_elbow_angle_deg",
    "right_elbow": "right_elbow_angle_deg",
    "left_wrist": "left_wrist_angle_deg",
    "right_wrist": "right_wrist_angle_deg",
}
```

**New helper** in `camera_tab.py`:

```python
def _pose_metric_value(result, metric_key: str) -> float | None:
    """Return the value for a metric key from a GolfPoseResult, or None."""
    attr = _POSE_METRIC_ATTR.get(metric_key)
    if attr is None:
        return None
    return getattr(result, attr, None)
```

**Rewritten `_draw_angles()`:**

```python
def _draw_angles(self, painter: QPainter, result) -> None:
    """Draw a configurable set of pose metrics in the top-left corner."""
    from .settings_config import load_settings
    from .metric_registry import METRIC_REGISTRY

    keys = load_settings().get("overlay_pose_metrics", [])
    if not keys:
        return

    lines = []
    for key in keys:
        md = METRIC_REGISTRY.get(key)
        if md is None:
            continue  # unknown key (typo, removed metric) — skip silently
        value = _pose_metric_value(result, key)
        if value is None:
            continue  # not available this frame
        label = md.label
        formatted = md.format(value)
        # Fixed column width for readability
        lines.append(f"{label:<14} {formatted:>8}")

    if not lines:
        return

    font = QFont("Monospace", 10)
    font.setStyleHint(QFont.TypeWriter)
    painter.setFont(font)

    # Background box
    fm = painter.fontMetrics()
    text_width = max(fm.horizontalAdvance(line) for line in lines)
    line_height = fm.height()
    box_w = text_width + 16
    box_h = line_height * len(lines) + 12
    margin = 8

    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(0, 0, 0, 160))
    painter.drawRoundedRect(margin, margin, box_w, box_h, 4, 4)

    # Text
    painter.setPen(QColor(255, 255, 0))
    y = margin + 6 + fm.ascent()
    for line in lines:
        painter.drawText(margin + 8, y, line)
        y += line_height
```

**Performance note:** `load_settings()` is called every paint. This is probably acceptable — the existing code base likely already caches settings in main_window and could pass them into the camera_tab widget, but for Bead 1 we keep the direct call to avoid touching the cross-widget wiring. If this shows up as a paint-time hot spot (unlikely at 30-60 Hz given settings is a trivial JSON file load), a follow-up bead can add caching.

Actually — reconsidering: settings load reads from disk every paint. That IS too slow. The rewrite must cache. Two options:

**A) Cache the list on the CameraTab widget.** Read once in `__init__`, update when settings change (signal-based). More infrastructure.

**B) Cache at module level with a small staleness window.** Store `(keys, load_time)` as a module global, only reload if >1 second old. Ugly but effective.

**C) Read from main_window's already-cached settings.** If CameraTab has a reference to main_window or to a settings object, just read from there.

**Decision for implementation plan:** Use (C) if main_window already passes settings to camera_tab; otherwise (A). Hard-code the decision to (A) in the plan — cleaner architecturally. Reading directly from disk every paint is unacceptable.

Revised `_draw_angles()` header: caches `overlay_pose_metrics` on the widget, invalidated by a method `refresh_overlay_config()` that can be called externally when settings change (manually for now; a proper signal can come later).

### 4. Tests

New file `tests/test_camera_overlay_config.py`:

- `test_default_overlay_list_has_four_metrics` — `AppSettings()` has 4 default keys
- `test_default_keys_all_exist_in_registry` — each default key is in `METRIC_REGISTRY`
- `test_pose_metric_value_maps_all_registry_keys` — `_POSE_METRIC_ATTR` covers all Camera/Pose registry keys
- `test_pose_metric_value_returns_none_for_unknown_key` — typo/removed key → None, no crash
- `test_pose_metric_value_returns_none_when_attribute_is_none` — missing pose data → None
- `test_pose_metric_value_returns_float_for_valid_key` — happy path
- `test_registry_has_elbow_and_wrist_entries` — regression check for the new registry entries
- `test_overlay_list_preserves_unknown_keys_in_settings` — `extra="allow"` on AppSettings means a user can set `overlay_pose_metrics=["x_factor","future_metric"]` in settings.json and pydantic doesn't reject it; the unknown key is filtered at render time

No Qt painter tests (Qt in CI is painful). Logic-level tests for the helper and registry; the draw loop itself is thin enough that unit-testing the helper + registry covers the meaningful behavior.

### 5. Backup files

Per user's standing request, backup every file being modified before the edit:

- `wbb_golf/ui/settings_config.py.bak.<timestamp>`
- `wbb_golf/ui/metric_registry.py.bak.<timestamp>`
- `wbb_golf/ui/camera_tab.py.bak.<timestamp>`

`.gitignore` already has `*.bak.*` from the pydantic bead.

## File list

| File | Change |
|---|---|
| `wbb_golf/ui/settings_config.py` | Add `overlay_pose_metrics: list[str]` field to `AppSettings` |
| `wbb_golf/ui/metric_registry.py` | Add 4 new `MetricDef` entries (left/right elbow, left/right wrist) |
| `wbb_golf/ui/camera_tab.py` | Rewrite `_draw_angles()` to be registry-driven; add `_POSE_METRIC_ATTR` constant, `_pose_metric_value()` helper, overlay-key caching on the widget |
| `tests/test_camera_overlay_config.py` | New test file (~7 tests) |

Plus 3 `.bak.*` backup files (untracked, gitignored).

Four source files touched, well under CLAUDE.md's 5-file phase limit. Single phase.

## Risks

1. **Settings caching strategy.** Reading `load_settings()` from disk every paint is too slow at 30-60 Hz. Implementation plan must cache the overlay list on the `CameraTab` widget with a method to refresh it. This is the only non-trivial implementation decision in the bead.

2. **Naming map drift.** `_POSE_METRIC_ATTR` is hand-maintained — if a new pose field is added to `GolfPoseResult` but not added to the map, it won't appear in the overlay. Mitigation: `test_pose_metric_value_maps_all_registry_keys` iterates every Camera/Pose registry entry and asserts the map has it. New registry entries → test fails → developer adds the mapping.

3. **Silent upgrade UX change.** Users with v0.5.41 settings upgrade to v0.5.42 and their overlay goes from 11 lines to 4. For most this is the fix they wanted; a few power users may want to restore the old dense display. Mitigation: release notes mention the change and show the JSON edit to restore: add keys to `overlay_pose_metrics` in `~/.config/shanktuary/settings.json`.

4. **CoM sway formatting.** `com_sway` uses `_fmt_suffix(".0f", "mm")`, different from the `°` suffix of the others. The registry formatter handles this correctly — the rewritten `_draw_angles()` calls `md.format(value)` which returns `"42 mm"` not `"42°"`. Verified by reading `_fmt_suffix` behavior in the existing registry code.

## Follow-up beads (out of scope)

- **Bead 1.1:** Configure-overlay GUI dialog — lets users check/uncheck overlay metrics without editing JSON. Possibly integrated into the existing `configure_tiles_dialog.py` or as a sibling.
- **Bead 1.5:** Add the 6 new pose angles (knee flex L/R, hip hinge, lead/right arm torso angle, spine vs vertical) — automatic overlay inclusion via registry.
- **Bead 2:** Phase-aware pose snapshots.
- **Bead 3:** Pose benchmarks with citations + coach panel comparison.
