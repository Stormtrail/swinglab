# Pydantic at I/O Boundaries Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Introduce Pydantic v2 validation at three I/O boundaries (user settings, update manifest, benchmark JSON) without touching the 60Hz processing hot path.

**Architecture:** Add `pydantic>=2.5` as a runtime dependency. Replace hand-rolled dict parsing in `settings_config.py`, `updater.py`, and `coach/benchmarks.py` with typed Pydantic models. Settings use a lenient per-field recovery policy; updater and benchmarks use strict validation with log-and-skip on failure. Public APIs of all three modules stay unchanged so callsites don't move.

**Tech Stack:** Python 3.12+, Pydantic v2, pytest, PySide6 (unchanged)

**Spec:** `docs/superpowers/specs/2026-04-08-pydantic-boundaries-design.md`

**Spec correction (captured here, not yet fixed in spec):** The design doc listed `updater.py` manifest fields as `version`, `url`, `sha256`, `size`, `released_at`, `notes`. The actual `latest.json` on R2 uses `version`, `windows_url`, `linux_url`, `notes`. This plan models the real fields. Task 9 updates the spec doc to match.

---

## File Structure

### Files created
- `tests/test_settings_config.py` — unit tests for settings load/save/recovery
- `tests/test_updater.py` — unit tests for update manifest validation

### Files modified
- `wbb_golf/ui/settings_config.py` — rewrite using `AppSettings(BaseModel)`
- `wbb_golf/updater.py` — add `UpdateManifest(BaseModel)` to `check_for_update()`
- `wbb_golf/coach/benchmarks.py` — replace `@dataclass` types with Pydantic models, replace `_parse_*` helpers with `model_validate()`
- `tests/test_coach_benchmarks.py` — add validation-failure cases
- `requirements.txt` — add `pydantic>=2.5`
- `pyproject.toml` — add `pydantic>=2.5` to dependencies
- `.gitignore` — add `*.bak.*` pattern for pre-edit backups
- `docs/superpowers/specs/2026-04-08-pydantic-boundaries-design.md` — correct manifest field list

### Files NOT touched
- Any file under `wbb_golf/processing/`, `wbb_golf/board/`, `wbb_golf/camera/`, `wbb_golf/recording/`
- Any existing test that currently passes

---

## Phase 1: Settings Config

### Task 1: Add pydantic dependency and backup files

**Files:**
- Modify: `requirements.txt`
- Modify: `pyproject.toml`
- Modify: `.gitignore`
- Backup: `wbb_golf/ui/settings_config.py.bak.<timestamp>`
- Backup: `wbb_golf/updater.py.bak.<timestamp>`
- Backup: `wbb_golf/coach/benchmarks.py.bak.<timestamp>`

- [ ] **Step 1: Backup the three target files**

Run:
```bash
cd ~/gt/wbb-golf
TS=$(date +%Y%m%d-%H%M%S)
cp wbb_golf/ui/settings_config.py wbb_golf/ui/settings_config.py.bak.$TS
cp wbb_golf/updater.py wbb_golf/updater.py.bak.$TS
cp wbb_golf/coach/benchmarks.py wbb_golf/coach/benchmarks.py.bak.$TS
ls wbb_golf/ui/settings_config.py.bak.* wbb_golf/updater.py.bak.* wbb_golf/coach/benchmarks.py.bak.*
```

Expected: three `.bak.*` files listed.

- [ ] **Step 2: Add `*.bak.*` to `.gitignore`**

Append the line `*.bak.*` to `.gitignore` (check it's not already there with `grep "bak" .gitignore` first — if present, skip).

- [ ] **Step 3: Add `pydantic>=2.5` to `requirements.txt`**

Append the line `pydantic>=2.5` to `requirements.txt`. Current last line is the `opengolfcoach>=0.1.0; python_version < "3.13"` entry — add the pydantic line after it.

- [ ] **Step 4: Add `pydantic>=2.5` to `pyproject.toml`**

Find the `dependencies = [...]` list in `pyproject.toml` and add `"pydantic>=2.5",` to it, preserving formatting.

- [ ] **Step 5: Install pydantic in the dev environment**

Run: `pip install 'pydantic>=2.5'`
Expected: `Successfully installed pydantic-2.x.x pydantic-core-2.x.x`

- [ ] **Step 6: Verify import works**

Run: `python -c "from pydantic import BaseModel, ConfigDict, Field, ValidationError; print('ok')"`
Expected output: `ok`

- [ ] **Step 7: Commit**

```bash
git add requirements.txt pyproject.toml .gitignore
git commit -m "build: add pydantic>=2.5 dependency"
```

---

### Task 2: Write failing tests for `AppSettings` pydantic model

**Files:**
- Create: `tests/test_settings_config.py`

- [ ] **Step 1: Write the failing test file**

Create `tests/test_settings_config.py` with this complete content:

```python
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
```

- [ ] **Step 2: Run the failing test to verify it fails for the right reason**

Run: `python -m pytest tests/test_settings_config.py -v`
Expected: all 10 tests fail — some will pass trivially (the existing dict-based loader handles some of these), but `test_bad_typed_field_dropped_and_defaulted` and `test_unknown_top_level_keys_preserved` will fail because the current loader either accepts the bad string (no validation) or doesn't preserve unknown keys across a save (current loader only writes what's in the dict it was given — this test *will* pass with the current loader because dict passthrough is trivial). Re-run and note which tests fail vs pass.

The likely **actual** failures before implementation:
- `test_bad_typed_field_dropped_and_defaulted`: current loader returns `audio_threshold == "not a number"` — fail at the `== 0.25` assertion.

Everything else may pass because the current loader is already lenient. That's expected — we're hardening the type-coercion path, not the unknown-key path.

- [ ] **Step 3: Commit the test file**

```bash
git add tests/test_settings_config.py
git commit -m "test: add AppSettings validation tests (failing)"
```

---

### Task 3: Implement `AppSettings` model and rewrite `settings_config.py`

**Files:**
- Modify: `wbb_golf/ui/settings_config.py`

- [ ] **Step 1: Rewrite `wbb_golf/ui/settings_config.py`**

Replace the entire file content with:

```python
"""Persistent application settings (JSON file in user config dir).

Uses Pydantic v2 for schema validation with a lenient recovery policy:
unknown top-level keys are preserved (for downgrade compatibility and
future-version round-tripping), and individual fields that fail type
validation are silently replaced with their defaults.

Public API is unchanged: ``load_settings()`` and ``save_settings()``
return and accept plain ``dict`` objects. Callsites do not need to
migrate.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger("shanktuary.settings")

CONFIG_DIR = Path.home() / ".config" / "shanktuary"
CONFIG_FILE = CONFIG_DIR / "settings.json"


class CameraSettings(BaseModel):
    """Persisted per-device camera resolution/fps/rotation."""

    model_config = ConfigDict(extra="ignore")

    width: int
    height: int
    fps: float
    rotation: int = 0


class AppSettings(BaseModel):
    """Top-level application settings schema.

    ``extra='allow'`` means unknown top-level keys are preserved through
    load/save cycles, so a user rolling back to an older version does not
    lose newer-version keys.
    """

    model_config = ConfigDict(extra="allow")

    board_orientation: Literal["landscape", "portrait"] = "landscape"
    first_launch_done: bool = False
    show_benchmarks: bool = False
    benchmark_gender: Literal["male", "female"] = "male"
    benchmark_handicap: int = 15
    audio_threshold: float = 0.25
    audio_cooldown: float = 2.0
    auto_replay: bool = False

    camera_settings: dict[str, CameraSettings] = Field(default_factory=dict)
    spatial_calibrations: dict[str, dict] = Field(default_factory=dict)


def _validate_lenient(raw: dict) -> AppSettings:
    """Validate ``raw`` into AppSettings, dropping bad fields on failure.

    On ValidationError, iterates the error list, removes each failing
    top-level field, and retries. Logs each dropped field. Falls back
    to an empty model (all defaults) if recovery itself fails.
    """
    try:
        return AppSettings.model_validate(raw)
    except ValidationError as e:
        bad_top_level = set()
        for err in e.errors():
            loc = err.get("loc") or ()
            if loc:
                bad_top_level.add(loc[0])
        cleaned = {k: v for k, v in raw.items() if k not in bad_top_level}
        for k in bad_top_level:
            log.warning("settings: dropping invalid field %r", k)
        try:
            return AppSettings.model_validate(cleaned)
        except ValidationError as e2:
            log.warning("settings: recovery failed (%s), using defaults", e2)
            return AppSettings()


def load_settings() -> dict:
    """Load settings dict, filling missing keys with defaults.

    Unknown keys in the file are preserved. Fields with invalid types
    are silently replaced with their defaults (warning logged).
    """
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return AppSettings().model_dump()
    if not isinstance(raw, dict):
        log.warning("settings: file does not contain a JSON object, using defaults")
        return AppSettings().model_dump()
    return _validate_lenient(raw).model_dump()


def save_settings(settings: dict) -> None:
    """Persist settings to disk.

    Validates through AppSettings on the way out so the written file is
    guaranteed to be loadable. Unknown keys are preserved (extra='allow').
    Invalid typed fields are dropped via the lenient recovery path.
    """
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    validated = _validate_lenient(settings)
    CONFIG_FILE.write_text(
        json.dumps(validated.model_dump(), indent=2), encoding="utf-8"
    )


def get_camera_settings(device_name: str) -> dict | None:
    """Return persisted ``{width, height, fps, rotation}`` for *device_name*, or ``None``."""
    cam_map = load_settings().get("camera_settings", {})
    return cam_map.get(device_name)


def save_camera_settings(device_name: str, width: int, height: int,
                         fps: float, rotation: int = 0) -> None:
    """Persist resolution/fps/rotation for a camera keyed by its device name."""
    settings = load_settings()
    cam_map = settings.setdefault("camera_settings", {})
    cam_map[device_name] = {
        "width": width, "height": height, "fps": fps, "rotation": rotation,
    }
    save_settings(settings)


def get_spatial_calibration(device_name: str) -> dict | None:
    """Return persisted spatial calibration dict for *device_name*, or ``None``."""
    cal_map = load_settings().get("spatial_calibrations", {})
    return cal_map.get(device_name)


def save_spatial_calibration(device_name: str, calibration_dict: dict) -> None:
    """Persist spatial calibration for a camera keyed by its device name."""
    settings = load_settings()
    cal_map = settings.setdefault("spatial_calibrations", {})
    cal_map[device_name] = calibration_dict
    save_settings(settings)
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `python -m pytest tests/test_settings_config.py -v`
Expected: all 10 tests pass.

- [ ] **Step 3: Run any existing settings-related tests to confirm no regression**

Run: `python -m pytest tests/ -v -k "settings"`
Expected: all pass, no new failures.

- [ ] **Step 4: Quick smoke test — import `main_window` to make sure the dict API still works**

Run: `python -c "from wbb_golf.ui.settings_config import load_settings, save_settings; s = load_settings(); print(type(s).__name__, sorted(s.keys())[:5])"`
Expected: `dict ['audio_cooldown', 'audio_threshold', 'auto_replay', 'benchmark_gender', 'benchmark_handicap']` (or similar — a real dict with the default keys).

- [ ] **Step 5: Commit**

```bash
git add wbb_golf/ui/settings_config.py
git commit -m "refactor: pydantic AppSettings model with lenient per-field recovery"
```

- [ ] **Step 6: STOP for user approval**

Report to user:
- Phase 1 complete
- Show test output
- Wait for approval before continuing to Phase 2.

---

## Phase 2: Updater Manifest

### Task 4: Write failing tests for `UpdateManifest` pydantic model

**Files:**
- Create: `tests/test_updater.py`

- [ ] **Step 1: Write the failing test file**

Create `tests/test_updater.py` with this complete content:

```python
"""Tests for update manifest validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestUpdateManifest:
    def test_valid_manifest_parses(self):
        from wbb_golf.updater import UpdateManifest
        m = UpdateManifest.model_validate({
            "version": "0.5.42",
            "windows_url": "https://releases.shanktuary.com/ShanktaurySwingLab-Setup-0.5.42.exe",
            "linux_url": "https://releases.shanktuary.com/ShanktaurySwingLab-0.5.42.AppImage",
            "notes": "bug fixes",
        })
        assert m.version == "0.5.42"
        assert str(m.windows_url).endswith(".exe")
        assert m.notes == "bug fixes"

    def test_missing_version_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "windows_url": "https://releases.shanktuary.com/x.exe",
            })

    def test_bad_version_string_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "version": "not-a-version",
                "windows_url": "https://releases.shanktuary.com/x.exe",
            })

    def test_bad_url_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "version": "0.5.42",
                "windows_url": "not a url",
            })

    def test_extra_field_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "version": "0.5.42",
                "windows_url": "https://releases.shanktuary.com/x.exe",
                "tampered_field": "evil",
            })

    def test_linux_url_optional(self):
        from wbb_golf.updater import UpdateManifest
        m = UpdateManifest.model_validate({
            "version": "0.5.42",
            "windows_url": "https://releases.shanktuary.com/x.exe",
        })
        assert m.linux_url is None

    def test_notes_defaults_to_empty_string(self):
        from wbb_golf.updater import UpdateManifest
        m = UpdateManifest.model_validate({
            "version": "0.5.42",
            "windows_url": "https://releases.shanktuary.com/x.exe",
        })
        assert m.notes == ""


class TestCheckForUpdate:
    def test_check_for_update_returns_none_on_malformed_manifest(self, monkeypatch):
        """If the remote manifest fails validation, check_for_update returns None."""
        from wbb_golf import updater

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return b'{"version": "0.5.99", "bogus_field": 1}'

        def fake_urlopen(*args, **kwargs):
            return FakeResp()

        monkeypatch.setattr(updater, "urlopen", fake_urlopen)
        monkeypatch.setattr(updater, "current_version", lambda: "0.5.41")
        result = updater.check_for_update()
        assert result is None

    def test_check_for_update_returns_dict_on_valid_newer_manifest(self, monkeypatch):
        from wbb_golf import updater

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return (
                    b'{"version": "0.5.99", '
                    b'"windows_url": "https://releases.shanktuary.com/x.exe", '
                    b'"linux_url": "https://releases.shanktuary.com/x.AppImage", '
                    b'"notes": "test"}'
                )

        def fake_urlopen(*args, **kwargs):
            return FakeResp()

        monkeypatch.setattr(updater, "urlopen", fake_urlopen)
        monkeypatch.setattr(updater, "current_version", lambda: "0.5.41")
        result = updater.check_for_update()
        assert result is not None
        assert result["version"] == "0.5.99"
        assert result["windows_url"] == "https://releases.shanktuary.com/x.exe"
```

- [ ] **Step 2: Run the failing tests**

Run: `python -m pytest tests/test_updater.py -v`
Expected: `ImportError: cannot import name 'UpdateManifest' from 'wbb_golf.updater'` on every test — the model doesn't exist yet.

- [ ] **Step 3: Commit the test file**

```bash
git add tests/test_updater.py
git commit -m "test: add UpdateManifest validation tests (failing)"
```

---

### Task 5: Add `UpdateManifest` model to `updater.py`

**Files:**
- Modify: `wbb_golf/updater.py`

- [ ] **Step 1: Add the model and wire it into `check_for_update()`**

Make these specific edits to `wbb_golf/updater.py`:

**Edit 1:** Add imports at the top (after the existing `from urllib.error import URLError` line):

```python
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator
```

**Edit 2:** Add the `UpdateManifest` model class right after the `MANIFEST_URL` and `DOWNLOAD_DIR` constants (before `_ssl_context`):

```python
class UpdateManifest(BaseModel):
    """Strict schema for the latest.json manifest on releases.shanktuary.com.

    extra='forbid' — a malformed or tampered manifest should never produce
    a successful update check.
    """

    model_config = ConfigDict(extra="forbid")

    version: str
    windows_url: HttpUrl | None = None
    linux_url: HttpUrl | None = None
    notes: str = ""

    @field_validator("version")
    @classmethod
    def _version_is_semver_like(cls, v: str) -> str:
        """Must look like N.N.N — lenient enough for pre-release suffixes."""
        parts = v.strip().lstrip("v").split(".")
        if len(parts) < 2:
            raise ValueError(f"version {v!r} is not semver-like")
        # First two parts must be ints; third can have suffixes.
        for p in parts[:2]:
            if not p.isdigit():
                raise ValueError(f"version {v!r} is not semver-like")
        return v
```

**Edit 3:** Modify `check_for_update()` to validate through the model. Replace the body from the `try:` block to the `return data` line (currently lines 98–113) with:

```python
    try:
        ctx = _ssl_context()
        req = Request(MANIFEST_URL, headers={"User-Agent": f"ShanktaurySwingLab/{local}"})
        with urlopen(req, timeout=10, context=ctx) as resp:
            raw = json.loads(resp.read())
    except (URLError, OSError, json.JSONDecodeError, ValueError) as e:
        log.warning("Update check failed: %s", e)
        return None

    try:
        manifest = UpdateManifest.model_validate(raw)
    except ValidationError as e:
        log.warning("Update manifest validation failed: %s", e)
        return None

    if not _is_newer(manifest.version, local):
        log.info("Up to date (remote=%s)", manifest.version)
        return None

    log.info("Update available: %s -> %s", local, manifest.version)
    # Return a dict for backward compat with download_url_for_platform()
    return {
        "version": manifest.version,
        "windows_url": str(manifest.windows_url) if manifest.windows_url else None,
        "linux_url": str(manifest.linux_url) if manifest.linux_url else None,
        "notes": manifest.notes,
    }
```

- [ ] **Step 2: Run the updater tests**

Run: `python -m pytest tests/test_updater.py -v`
Expected: all 9 tests pass.

- [ ] **Step 3: Smoke test — import check**

Run: `python -c "from wbb_golf.updater import check_for_update, UpdateManifest, download_url_for_platform; print('ok')"`
Expected: `ok`

- [ ] **Step 4: Run any existing updater tests**

Run: `python -m pytest tests/ -v -k "updater or update"`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add wbb_golf/updater.py
git commit -m "refactor: pydantic UpdateManifest validation for latest.json"
```

- [ ] **Step 6: STOP for user approval**

Report to user:
- Phase 2 complete
- Show test output
- Wait for approval before continuing to Phase 3.

---

## Phase 3: Benchmarks

### Task 6: Add failing validation tests to `test_coach_benchmarks.py`

**Files:**
- Modify: `tests/test_coach_benchmarks.py`

- [ ] **Step 1: Append new test class to `tests/test_coach_benchmarks.py`**

Add this complete test class to the end of `tests/test_coach_benchmarks.py`:

```python


class TestBenchmarkValidation:
    """Tests for pydantic-based benchmark file validation."""

    def test_benchmark_stat_model_constructs_from_kwargs(self):
        from wbb_golf.coach.benchmarks import BenchmarkStat
        s = BenchmarkStat(mean=100.0, std=5.0)
        assert s.mean == 100.0
        assert s.std == 5.0

    def test_benchmark_stat_std_defaults_to_zero(self):
        from wbb_golf.coach.benchmarks import BenchmarkStat
        s = BenchmarkStat(mean=50.0)
        assert s.std == 0.0

    def test_tour_benchmark_file_validates(self):
        from wbb_golf.coach.benchmarks import TourBenchmarkFile
        f = TourBenchmarkFile.model_validate({
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "Test Tour",
            "clubs": {
                "driver": {
                    "club_speed_mph": {"mean": 110.0, "std": 4.0},
                },
            },
            "force_plate": {
                "peak_force_bw": {"mean": 1.4, "std": 0.1},
            },
        })
        assert f.label == "Test Tour"
        assert f.clubs["driver"].club_speed_mph.mean == 110.0
        assert f.force_plate.peak_force_bw.mean == 1.4

    def test_amateur_benchmark_file_validates(self):
        from wbb_golf.coach.benchmarks import AmateurBenchmarkFile
        f = AmateurBenchmarkFile.model_validate({
            "source": "test",
            "gender": "male",
            "level": "amateur",
            "handicap_groups": {
                "scratch": {
                    "handicap_range": [0, 0],
                    "label": "Scratch Male",
                    "clubs": {
                        "driver": {
                            "club_speed_mph": {"mean": 110.0, "std": 5.0},
                        },
                    },
                    "force_plate": {
                        "peak_force_bw": {"mean": 1.3, "std": 0.15},
                    },
                },
            },
        })
        group = f.handicap_groups["scratch"]
        assert group.label == "Scratch Male"
        assert group.handicap_range == (0, 0)
        assert group.clubs["driver"].club_speed_mph.mean == 110.0

    def test_malformed_stat_rejects_file(self, tmp_path, monkeypatch):
        """A benchmark file with a malformed stat should be skipped with a log."""
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore

        bad_data = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "Bad Tour",
            "clubs": {
                "driver": {
                    "club_speed_mph": {"std": 4.0},  # missing "mean"
                },
            },
        }
        bad_file = tmp_path / "bad_tour.json"
        bad_file.write_text(json.dumps(bad_data))

        store = BenchmarkStore(data_dir=tmp_path)
        store.load()
        # File should be skipped — "Bad Tour" not loaded
        assert "Bad Tour" not in store.available_tours

    def test_missing_clubs_key_on_tour_file_is_skipped(self, tmp_path):
        import json
        from wbb_golf.coach.benchmarks import BenchmarkStore

        bad_data = {
            "source": "test",
            "gender": "male",
            "level": "professional",
            "label": "No Clubs Tour",
            # "clubs" key missing
        }
        bad_file = tmp_path / "no_clubs.json"
        bad_file.write_text(json.dumps(bad_data))

        store = BenchmarkStore(data_dir=tmp_path)
        store.load()
        assert "No Clubs Tour" not in store.available_tours

    def test_existing_real_pga_file_still_loads(self):
        """Regression: the shipped pga_tour.json must validate cleanly."""
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        assert "PGA Tour" in store.available_tours
        bm = store.get_tour_benchmark("PGA Tour", "driver")
        assert bm is not None
        assert bm.club_speed_mph.mean == pytest.approx(114.3)

    def test_existing_real_amateur_file_still_loads(self):
        from wbb_golf.coach.benchmarks import BenchmarkStore
        store = BenchmarkStore()
        store.load()
        label, bm = store.get_amateur_benchmark("male", 5, "driver")
        assert bm is not None
        assert bm.club_speed_mph is not None
```

- [ ] **Step 2: Run the failing tests**

Run: `python -m pytest tests/test_coach_benchmarks.py::TestBenchmarkValidation -v`
Expected: tests that import `TourBenchmarkFile` / `AmateurBenchmarkFile` fail with `ImportError` — those models don't exist yet.

- [ ] **Step 3: Commit the test additions**

```bash
git add tests/test_coach_benchmarks.py
git commit -m "test: add benchmark pydantic validation tests (failing)"
```

---

### Task 7: Rewrite `benchmarks.py` with pydantic models

**Files:**
- Modify: `wbb_golf/coach/benchmarks.py`

- [ ] **Step 1: Replace the entire file content**

Replace `wbb_golf/coach/benchmarks.py` with:

```python
"""Benchmark data store — loads and queries JSON benchmark files.

Uses Pydantic v2 for strict validation of benchmark JSON files.
A malformed file is logged and skipped at load time rather than
silently producing broken data that crashes later at graph-render.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


log = logging.getLogger("shanktuary.benchmarks")

BENCHMARKS_DIR = Path(__file__).parent / "data"


class BenchmarkStat(BaseModel):
    """A single benchmark statistic (mean ± std)."""

    model_config = ConfigDict(extra="ignore")

    mean: float
    std: float = 0.0


class ForcePlateBenchmark(BaseModel):
    """Benchmark stats for force plate metrics (club-independent)."""

    model_config = ConfigDict(extra="ignore")

    peak_pct_right_backswing: BenchmarkStat | None = None
    pct_left_at_impact: BenchmarkStat | None = None
    peak_force_bw: BenchmarkStat | None = None
    transition_duration_s: BenchmarkStat | None = None
    backswing_duration_s: BenchmarkStat | None = None
    downswing_duration_s: BenchmarkStat | None = None
    peak_cop_speed_mm_s: BenchmarkStat | None = None
    peak_torque_nm: BenchmarkStat | None = None


class ClubBenchmark(BaseModel):
    """Benchmark stats for one club."""

    model_config = ConfigDict(extra="ignore")

    club_speed_mph: BenchmarkStat | None = None
    ball_speed_mph: BenchmarkStat | None = None
    launch_angle_deg: BenchmarkStat | None = None
    spin_rpm: BenchmarkStat | None = None
    carry_yds: BenchmarkStat | None = None
    aoa_deg: BenchmarkStat | None = None
    smash_factor: BenchmarkStat | None = None


class HandicapGroup(BaseModel):
    """One amateur handicap group: a range and per-club benchmarks."""

    model_config = ConfigDict(extra="ignore")

    label: str
    handicap_range: tuple[int, int]
    clubs: dict[str, ClubBenchmark] = Field(default_factory=dict)
    force_plate: ForcePlateBenchmark | None = None


class TourBenchmarkFile(BaseModel):
    """Top-level schema for pga_tour.json / lpga_tour.json."""

    model_config = ConfigDict(extra="ignore")

    gender: Literal["male", "female"] = "male"
    level: Literal["professional"]
    label: str
    clubs: dict[str, ClubBenchmark]
    force_plate: ForcePlateBenchmark | None = None


class AmateurBenchmarkFile(BaseModel):
    """Top-level schema for amateur_male.json / amateur_female.json."""

    model_config = ConfigDict(extra="ignore")

    gender: Literal["male", "female"]
    level: Literal["amateur"]
    handicap_groups: dict[str, HandicapGroup]


class BenchmarkStore:
    """Loads benchmark JSON files and provides lookup by profile."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._dir = data_dir or BENCHMARKS_DIR
        self._tour: dict[str, dict[str, ClubBenchmark]] = {}
        self._amateur: dict[str, dict[str, dict[str, ClubBenchmark]]] = {}
        self._tour_labels: dict[str, str] = {}
        self._amateur_groups: dict[str, list[dict[str, Any]]] = {}
        self._tour_fp: dict[str, ForcePlateBenchmark] = {}
        self._amateur_fp: dict[str, dict[str, ForcePlateBenchmark]] = {}
        self._loaded = False

    def load(self) -> None:
        """Load all benchmark files from data directory."""
        if self._loaded:
            return
        if not self._dir.is_dir():
            self._loaded = True
            return

        for path in sorted(self._dir.glob("*.json")):
            if path.name == "tpi_faults.json":
                continue
            try:
                raw = json.loads(path.read_text())
            except (json.JSONDecodeError, OSError) as e:
                log.error("benchmark: cannot read %s: %s", path.name, e)
                continue
            self._load_file(path.name, raw)
        self._loaded = True

    def _load_file(self, filename: str, raw: dict) -> None:
        level = raw.get("level")
        try:
            if level == "professional":
                tour_file = TourBenchmarkFile.model_validate(raw)
                self._tour[tour_file.label] = dict(tour_file.clubs)
                self._tour_labels[tour_file.label] = tour_file.gender
                if tour_file.force_plate is not None:
                    self._tour_fp[tour_file.label] = tour_file.force_plate
            elif level == "amateur":
                am_file = AmateurBenchmarkFile.model_validate(raw)
                gender = am_file.gender
                if gender not in self._amateur:
                    self._amateur[gender] = {}
                    self._amateur_groups[gender] = []
                    self._amateur_fp[gender] = {}
                for _key, group in am_file.handicap_groups.items():
                    self._amateur[gender][group.label] = dict(group.clubs)
                    self._amateur_groups[gender].append({
                        "label": group.label,
                        "range": list(group.handicap_range),
                    })
                    if group.force_plate is not None:
                        self._amateur_fp[gender][group.label] = group.force_plate
            else:
                log.warning("benchmark %s: unknown level %r, skipping", filename, level)
        except ValidationError as e:
            log.error("benchmark %s: validation failed, skipping: %s", filename, e)

    def get_tour_benchmark(self, tour: str, club: str) -> ClubBenchmark | None:
        """Get tour benchmark for a specific club.

        tour: "PGA Tour" or "LPGA Tour"
        club: "driver", "7_iron", etc.
        """
        self.load()
        tour_data = self._tour.get(tour)
        if tour_data is None:
            return None
        return tour_data.get(club)

    def get_amateur_benchmark(self, gender: str, handicap: int,
                              club: str) -> tuple[str, ClubBenchmark | None]:
        """Get the closest amateur benchmark for a handicap and club.

        Returns (group_label, benchmark) or ("", None) if not found.
        """
        self.load()
        groups = self._amateur_groups.get(gender, [])
        best_label = ""
        best_dist = 999

        for group_info in groups:
            lo, hi = group_info["range"]
            mid = (lo + hi) / 2
            dist = abs(handicap - mid)
            if lo <= handicap <= hi:
                best_label = group_info["label"]
                break
            if dist < best_dist:
                best_dist = dist
                best_label = group_info["label"]

        if not best_label:
            return "", None

        gender_data = self._amateur.get(gender, {})
        group_data = gender_data.get(best_label, {})
        return best_label, group_data.get(club)

    def get_comparison_benchmark(self, gender: str, handicap: int,
                                 club: str) -> tuple[str, ClubBenchmark | None]:
        """Get the most appropriate benchmark — amateur if available, else tour."""
        label, bm = self.get_amateur_benchmark(gender, handicap, club)
        if bm is not None:
            return label, bm
        tour = "LPGA Tour" if gender == "female" else "PGA Tour"
        bm = self.get_tour_benchmark(tour, club)
        return tour, bm

    def get_force_plate_benchmark(self, gender: str = "male",
                                  handicap: int | None = None) -> tuple[str, ForcePlateBenchmark | None]:
        """Get the best force plate benchmark for the given profile.

        If handicap is provided, tries amateur data first, then falls
        back to tour.  If handicap is None, returns tour data directly.
        """
        self.load()

        if handicap is not None:
            groups = self._amateur_groups.get(gender, [])
            best_label = ""
            best_dist = 999
            for group_info in groups:
                lo, hi = group_info["range"]
                mid = (lo + hi) / 2
                if lo <= handicap <= hi:
                    best_label = group_info["label"]
                    break
                dist = abs(handicap - mid)
                if dist < best_dist:
                    best_dist = dist
                    best_label = group_info["label"]
            if best_label:
                fp = self._amateur_fp.get(gender, {}).get(best_label)
                if fp is not None:
                    return best_label, fp

        tour = "LPGA Tour" if gender == "female" else "PGA Tour"
        fp = self._tour_fp.get(tour)
        return tour, fp

    @property
    def available_tours(self) -> list[str]:
        self.load()
        return list(self._tour.keys())
```

- [ ] **Step 2: Run the benchmark tests**

Run: `python -m pytest tests/test_coach_benchmarks.py -v`
Expected: all tests pass (original ones + the new `TestBenchmarkValidation` class).

- [ ] **Step 3: Run the full test suite to catch any regression**

Run: `python -m pytest tests/ -v 2>&1 | tail -40`
Expected: all tests pass. If any tests in `coach/`, `ui/coach_panel`, `ui/pressure_dist`, or `ui/main_window` that use `ClubBenchmark`/`BenchmarkStat` attributes fail, inspect — the pydantic models expose the same attribute names as the old dataclasses, so this should be transparent, but verify.

- [ ] **Step 4: Smoke test — load real data and query it**

Run:
```bash
python -c "
from wbb_golf.coach.benchmarks import BenchmarkStore
s = BenchmarkStore()
s.load()
print('tours:', s.available_tours)
bm = s.get_tour_benchmark('PGA Tour', 'driver')
print('pga driver cs:', bm.club_speed_mph.mean if bm else None)
label, am = s.get_amateur_benchmark('male', 5, 'driver')
print('am 5hcp:', label, am.club_speed_mph.mean if am else None)
label, fp = s.get_force_plate_benchmark('male', 10)
print('fp 10hcp:', label, fp.peak_force_bw.mean if fp and fp.peak_force_bw else None)
"
```
Expected: tour list includes `PGA Tour` and `LPGA Tour`, driver speed around 114.3, amateur and force-plate values populated.

- [ ] **Step 5: Commit**

```bash
git add wbb_golf/coach/benchmarks.py
git commit -m "refactor: pydantic benchmark file validation with log-and-skip"
```

- [ ] **Step 6: STOP for user approval**

Report to user:
- Phase 3 complete
- Show full test suite output tail
- Wait for approval before continuing to Phase 4.

---

## Phase 4: Verification and Release Prep

### Task 8: PyInstaller bundling verification

**Files:**
- Read-only: `wbb_golf.spec`

- [ ] **Step 1: Check if `pydantic_core` is referenced in the spec**

Run: `grep -n "pydantic" wbb_golf.spec`
Expected: no matches (first time pydantic is added). This is fine — PyInstaller's auto-discovery usually finds pydantic_core through the import graph.

- [ ] **Step 2: Run a local PyInstaller build**

Run: `python -m PyInstaller wbb_golf.spec -y 2>&1 | tail -30`
Expected: build completes. Look for warnings mentioning `pydantic_core` being missing.

If there are missing-module warnings for `pydantic_core`, add this to `wbb_golf.spec` inside the `Analysis(...)` call:
```python
hiddenimports=['pydantic_core'],
```
(Merge with any existing `hiddenimports` list.)

- [ ] **Step 3: Launch the frozen build briefly to confirm it starts**

Run: `./dist/wbb_golf/wbb_golf --help 2>&1 | head -20`
(If the app doesn't have `--help`, just launch it: `./dist/wbb_golf/wbb_golf &` and kill it after 5 seconds with `pkill -f wbb_golf`.)
Expected: no import error mentioning pydantic.

- [ ] **Step 4: Commit spec change if any was needed**

```bash
# Only if wbb_golf.spec was modified
git add wbb_golf.spec
git commit -m "build: add pydantic_core to PyInstaller hiddenimports"
```

If no change was needed, skip this step.

---

### Task 9: Fix spec doc manifest field list

**Files:**
- Modify: `docs/superpowers/specs/2026-04-08-pydantic-boundaries-design.md`

- [ ] **Step 1: Correct the updater manifest field list in the spec**

In `docs/superpowers/specs/2026-04-08-pydantic-boundaries-design.md`, find the section "### 2. `wbb_golf/updater.py`" and replace the `UpdateManifest` field list. The current (incorrect) list mentions `url`, `sha256`, `size`, `released_at`. Replace it with:

```
UpdateManifest(BaseModel)
  model_config = ConfigDict(extra="forbid")

  version: str           # validated as semver-like (first two parts must be digits)
  windows_url: HttpUrl | None = None
  linux_url: HttpUrl | None = None
  notes: str = ""
```

Also remove the paragraph starting with "SHA-256 validation via..." since there's no sha256 field.

Keep the error-handling paragraph and the "net win" paragraph unchanged.

- [ ] **Step 2: Commit the spec correction**

```bash
git add docs/superpowers/specs/2026-04-08-pydantic-boundaries-design.md
git commit -m "docs: correct UpdateManifest field list to match real latest.json"
```

---

### Task 10: Final verification and backup cleanup

**Files:**
- None (verification only)

- [ ] **Step 1: Run the full test suite one more time**

Run: `python -m pytest tests/ -v 2>&1 | tail -20`
Expected: all tests pass, no warnings about pydantic deprecations.

- [ ] **Step 2: Count new tests**

Run: `python -m pytest tests/test_settings_config.py tests/test_updater.py tests/test_coach_benchmarks.py::TestBenchmarkValidation --collect-only -q | wc -l`
Expected: around 25–28 (10 settings + 9 updater + 8 benchmark validation).

- [ ] **Step 3: Report backup files to user**

Run: `ls wbb_golf/ui/settings_config.py.bak.* wbb_golf/updater.py.bak.* wbb_golf/coach/benchmarks.py.bak.*`
Expected: three backup files listed.

Report the backup paths to the user and let them delete the backups when they're satisfied. Do not delete the backups automatically.

- [ ] **Step 4: Final report**

Report to user:
- All 4 phases complete
- Full test suite passing
- New test count
- Backup file paths (user decides when to delete)
- Any PyInstaller issues encountered

---

## Summary of Commits

After implementation, the git log should show these commits in order:

1. `build: add pydantic>=2.5 dependency`
2. `test: add AppSettings validation tests (failing)`
3. `refactor: pydantic AppSettings model with lenient per-field recovery`
4. `test: add UpdateManifest validation tests (failing)`
5. `refactor: pydantic UpdateManifest validation for latest.json`
6. `test: add benchmark pydantic validation tests (failing)`
7. `refactor: pydantic benchmark file validation with log-and-skip`
8. `build: add pydantic_core to PyInstaller hiddenimports` (conditional)
9. `docs: correct UpdateManifest field list to match real latest.json`

Nine commits, three phased approval gates (after Tasks 3, 5, and 7), one final report.
