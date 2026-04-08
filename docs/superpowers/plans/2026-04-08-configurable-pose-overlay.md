# Configurable Pose Overlay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the hardcoded pose angle overlay in `camera_tab.py` with a registry-driven list configurable via `AppSettings.overlay_pose_metrics`.

**Architecture:** Extend the existing `METRIC_REGISTRY` with elbow/wrist entries. Add `overlay_pose_metrics: list[str]` to `AppSettings`. Rewrite `CameraTabWidget._draw_angles()` to read the cached key list, look each up in the registry, and format via the registry's format function. Cache the key list on the widget — do NOT call `load_settings()` per paint.

**Tech Stack:** Python 3.12+, Pydantic v2 (already present), PySide6, pytest

**Spec:** `docs/superpowers/specs/2026-04-08-configurable-pose-overlay-design.md`

---

## File Structure

### Files created
- `tests/test_camera_overlay_config.py` — logic tests for overlay config

### Files modified
- `wbb_golf/ui/settings_config.py` — add `overlay_pose_metrics` field to `AppSettings`
- `wbb_golf/ui/metric_registry.py` — add 4 new `MetricDef` entries for elbow/wrist
- `wbb_golf/ui/camera_tab.py` — add `_POSE_METRIC_ATTR` constant, `_pose_metric_value()` helper, cache overlay keys in `__init__`, rewrite `_draw_angles()`

### Backups created
- `wbb_golf/ui/settings_config.py.bak.<ts>`
- `wbb_golf/ui/metric_registry.py.bak.<ts>`
- `wbb_golf/ui/camera_tab.py.bak.<ts>`

---

## Task 1: Backups + settings field + registry entries

**Files:**
- Backup: `wbb_golf/ui/settings_config.py.bak.<ts>`
- Backup: `wbb_golf/ui/metric_registry.py.bak.<ts>`
- Backup: `wbb_golf/ui/camera_tab.py.bak.<ts>`
- Modify: `wbb_golf/ui/settings_config.py`
- Modify: `wbb_golf/ui/metric_registry.py`

- [ ] **Step 1: Back up the three files that will be modified**

```bash
cd /home/shreen/gt/wbb-golf
TS=$(date +%Y%m%d-%H%M%S)
cp wbb_golf/ui/settings_config.py wbb_golf/ui/settings_config.py.bak.$TS
cp wbb_golf/ui/metric_registry.py wbb_golf/ui/metric_registry.py.bak.$TS
cp wbb_golf/ui/camera_tab.py wbb_golf/ui/camera_tab.py.bak.$TS
ls wbb_golf/ui/*.bak.$TS
```
Expected: three `.bak.<ts>` files listed.

- [ ] **Step 2: Add `overlay_pose_metrics` field to `AppSettings` in `wbb_golf/ui/settings_config.py`**

Find the `AppSettings` class body. Add the new field after `auto_replay: bool = False` and before `camera_settings: dict[str, CameraSettings] = Field(default_factory=dict)`:

```python
    overlay_pose_metrics: list[str] = Field(default_factory=lambda: [
        "hip_rotation",
        "shoulder_rotation",
        "x_factor",
        "torso_forward_bend",
    ])
```

- [ ] **Step 3: Add 4 elbow/wrist MetricDef entries to `wbb_golf/ui/metric_registry.py`**

Find the Camera/Pose section in the registry. After the existing `MetricDef("com_sway", ...)` entry and BEFORE the `]` that closes the `defs = [...]` list, add:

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

- [ ] **Step 4: Verify both files compile cleanly**

```bash
python -c "from wbb_golf.ui.settings_config import AppSettings; s = AppSettings(); print('keys:', s.overlay_pose_metrics)"
```
Expected: `keys: ['hip_rotation', 'shoulder_rotation', 'x_factor', 'torso_forward_bend']`

```bash
python -c "from wbb_golf.ui.metric_registry import METRIC_REGISTRY; print('elbow in registry:', 'left_elbow' in METRIC_REGISTRY, 'right_wrist in registry:', 'right_wrist' in METRIC_REGISTRY)"
```
Expected: `elbow in registry: True right_wrist in registry: True`

- [ ] **Step 5: Commit**

```bash
git add wbb_golf/ui/settings_config.py wbb_golf/ui/metric_registry.py
git commit -m "feat: register elbow/wrist metrics and add overlay_pose_metrics setting"
```

---

## Task 2: Write failing test file

**Files:**
- Create: `tests/test_camera_overlay_config.py`

- [ ] **Step 1: Create `tests/test_camera_overlay_config.py` with this content:**

```python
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
```

- [ ] **Step 2: Run the new tests — several should fail**

```bash
cd /home/shreen/gt/wbb-golf
python -m pytest tests/test_camera_overlay_config.py -v 2>&1 | tail -30
```
Expected failures:
- `test_pose_metric_attr_map_covers_all_camera_pose_registry_keys` — fails with ImportError because `_POSE_METRIC_ATTR` doesn't exist yet
- `test_pose_metric_value_returns_none_for_unknown_key` — fails with ImportError because `_pose_metric_value` doesn't exist
- `test_pose_metric_value_returns_none_when_attribute_is_none` — same ImportError
- `test_pose_metric_value_returns_float_for_valid_key` — same ImportError
- `test_pose_metric_value_handles_com_sway_special_attr` — same ImportError

Expected passes (because Task 1 already landed):
- `test_default_overlay_list_has_four_metrics`
- `test_default_overlay_keys_all_exist_in_registry`
- `test_registry_has_elbow_and_wrist_entries`
- `test_overlay_list_accepts_unknown_keys_in_settings_file`

If the pass/fail split doesn't match: diagnose before committing.

- [ ] **Step 3: Commit**

```bash
git add tests/test_camera_overlay_config.py
git commit -m "test: add configurable pose overlay tests (partially failing)"
```

---

## Task 3: Rewrite `_draw_angles()` in camera_tab.py

**Files:**
- Modify: `wbb_golf/ui/camera_tab.py`

- [ ] **Step 1: Read `wbb_golf/ui/camera_tab.py` lines 1–60 to understand imports and class structure**

Note for the implementer: the file imports `QPainter`, `QPen`, `QColor`, `QFont` from `PySide6.QtGui`. It imports `Qt` from `PySide6.QtCore`. It defines `CameraTabWidget(QWidget)` starting around line 48 with `__init__(self, camera_id: str = "", parent=None)`.

- [ ] **Step 2: Add the `_POSE_METRIC_ATTR` module-level constant**

Add this constant immediately before the `class CameraTabWidget(QWidget):` declaration (around line 47):

```python
# Maps METRIC_REGISTRY keys for Camera/Pose metrics to GolfPoseResult attributes.
# Kept here because this is a UI-layer concern — the pose model has no registry dep.
# If a new Camera/Pose metric is added to METRIC_REGISTRY, add its attribute name here.
# test_pose_metric_attr_map_covers_all_camera_pose_registry_keys enforces this.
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


def _pose_metric_value(result, metric_key: str) -> float | None:
    """Return the value for a registry key from a GolfPoseResult, or None.

    Handles unknown keys and missing attributes gracefully — both return None.
    """
    attr = _POSE_METRIC_ATTR.get(metric_key)
    if attr is None:
        return None
    return getattr(result, attr, None)
```

- [ ] **Step 3: Cache the overlay key list in `__init__`**

Find `CameraTabWidget.__init__(self, camera_id: str = "", parent=None) -> None:`. At the END of `__init__` (after all existing initialization, just before the method ends), add:

```python
        # Cache the configurable pose overlay metric keys. Read once at
        # construction to avoid reading settings.json on every paint.
        # Settings changes take effect on app restart or via
        # refresh_overlay_config() called externally.
        from .settings_config import load_settings
        self._overlay_keys: list[str] = list(
            load_settings().get("overlay_pose_metrics", [])
        )
```

- [ ] **Step 4: Add `refresh_overlay_config()` method**

Add a new public method on `CameraTabWidget`, placing it immediately after `__init__`:

```python
    def refresh_overlay_config(self) -> None:
        """Re-read the overlay metric key list from settings.

        Call this after the user changes overlay settings so the new
        list takes effect without restarting the app.
        """
        from .settings_config import load_settings
        self._overlay_keys = list(
            load_settings().get("overlay_pose_metrics", [])
        )
        self.update()
```

- [ ] **Step 5: Rewrite the body of `_draw_angles()`**

Find the existing `_draw_angles(self, painter: QPainter, result)` method (around line 522). Replace its entire body (from the docstring onward) with:

```python
    def _draw_angles(self, painter: QPainter, result) -> None:
        """Draw a configurable set of pose metrics in the top-left corner.

        The metric keys displayed are controlled by
        AppSettings.overlay_pose_metrics, cached on the widget at
        construction and refreshed via refresh_overlay_config().
        """
        from .metric_registry import METRIC_REGISTRY

        keys = self._overlay_keys
        if not keys:
            return

        lines = []
        for key in keys:
            md = METRIC_REGISTRY.get(key)
            if md is None:
                continue  # typo / removed / future metric — silently skip
            value = _pose_metric_value(result, key)
            if value is None:
                continue  # not available this frame
            label = md.label
            formatted = md.format(value)
            lines.append(f"{label:<16} {formatted:>10}")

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

Note: `md.format(value)` — verify by grepping `metric_registry.py` that `MetricDef` has a `format` attribute (it does — used elsewhere in the codebase). If it's called `formatter` or `fmt` instead, adjust to match.

- [ ] **Step 6: Run all new tests**

```bash
cd /home/shreen/gt/wbb-golf
python -m pytest tests/test_camera_overlay_config.py -v 2>&1 | tail -30
```
Expected: all 9 tests pass.

- [ ] **Step 7: Run the full test suite to catch regressions**

```bash
python -m pytest tests/ 2>&1 | tail -15
```
Expected: 618+ tests pass, no regressions. Number will be slightly higher because of the 9 new tests → should be 627+.

- [ ] **Step 8: Smoke test the imports**

```bash
python -c "
from wbb_golf.ui.camera_tab import _POSE_METRIC_ATTR, _pose_metric_value
from wbb_golf.ui.metric_registry import METRIC_REGISTRY
from wbb_golf.ui.settings_config import AppSettings
print('camera_pose_in_registry:', sum(1 for k,v in METRIC_REGISTRY.items() if v.category == 'Camera/Pose'))
print('attr_map_size:', len(_POSE_METRIC_ATTR))
print('defaults:', AppSettings().overlay_pose_metrics)
"
```
Expected:
- `camera_pose_in_registry: 13` (9 original + 4 new elbow/wrist)
- `attr_map_size: 13`
- `defaults: ['hip_rotation', 'shoulder_rotation', 'x_factor', 'torso_forward_bend']`

- [ ] **Step 9: Commit**

```bash
git add wbb_golf/ui/camera_tab.py
git commit -m "refactor: registry-driven configurable pose overlay in camera_tab"
```

---

## Task 4: Final verification + merge prep

- [ ] **Step 1: Full test suite one more time**
```bash
cd /home/shreen/gt/wbb-golf
python -m pytest tests/ 2>&1 | tail -10
```
Expected: all pass.

- [ ] **Step 2: Git log of the bead**
```bash
git log --oneline main..HEAD
```
Expected: 4 commits (spec, settings+registry, tests, refactor).

- [ ] **Step 3: Report backup files**
```bash
ls wbb_golf/ui/*.bak.*
```

- [ ] **Step 4: Final report to controller**

Include:
- Status
- Commit count
- Full suite result
- Backup paths
- Any concerns
