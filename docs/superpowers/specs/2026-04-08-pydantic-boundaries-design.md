# Pydantic at I/O Boundaries — Design

**Date:** 2026-04-08
**Target version:** v0.5.42
**Status:** Approved

## Goal

Introduce Pydantic v2 models at the three I/O boundaries where schema validation pays off, without disturbing the 60Hz processing hot path.

## Rationale

wbb-golf has ~25+ `@dataclass` types. The hot-path ones (sensor frames, CoP, phase, velocity, compression, torque, pose annotations) run at 60Hz and must stay on raw dataclasses — Pydantic's per-construction overhead is unacceptable there. But three files handle untrusted or long-lived JSON and currently parse it with raw dicts + `.get()`:

1. **`wbb_golf/ui/settings_config.py`** — user config file at `~/.config/shanktuary/settings.json`, accumulates significant state (camera resolutions, spatial calibrations, OBS overlay layout, audio config) over a v0.5.41 user's install lifetime.
2. **`wbb_golf/updater.py`** — downloads `latest.json` from `releases.shanktuary.com`. Network boundary, untrusted input.
3. **`wbb_golf/coach/benchmarks.py`** — loads PGA/LPGA/amateur benchmark JSON files bundled with the app. Malformed data currently surfaces as a crash at graph-render time instead of at load time.

## Error Policy

Different boundaries get different policies, driven by whether failure should be loud or preserve state:

| File | Policy | Reason |
|---|---|---|
| `settings_config.py` | Lenient (per-field recovery) | Users have months of accumulated state. One renamed field must not wipe spatial calibrations or camera resolutions. Auto-updater pushes upgrades — users don't choose when to take the hit. |
| `updater.py` | Strict (`extra="forbid"`, log+skip) | Network input. A tampered or malformed manifest should never trigger a download. Loud failure is correct. |
| `benchmarks.py` | Strict (log+skip file) | App-bundled data we control. A typo in a benchmark JSON should fail at load, not at graph-render. |

## Scope

### In scope

- Add `pydantic>=2.5` to `requirements.txt` and `pyproject.toml`.
- Create pydantic models for settings, update manifest, and benchmark JSON schemas.
- Rewrite the three target files to use the models internally.
- Preserve existing public APIs (`load_settings()` / `save_settings()`, `BenchmarkStore.get_*`, `updater.check_for_update()` etc.) so callsites don't change in this bead.
- Add unit tests covering validation, error recovery, and round-trip behavior.
- Verify PyInstaller Windows build still works with pydantic bundled.

### Out of scope

- Converting any 60Hz hot-path code to pydantic.
- Converting `board/`, `camera/`, `processing/`, `recording/` dataclasses.
- Migrating settings callsites from `dict` to typed model (follow-up bead).
- Writing explicit schema migrations (lenient policy for settings makes them unnecessary for now).
- Modeling `spatial_calibrations` values — shape is still evolving, leave as `dict[str, dict]`.

## Component Design

### 1. `wbb_golf/ui/settings_config.py`

**New models:**

```
CameraSettings(BaseModel)
  width: int
  height: int
  fps: float
  rotation: int = 0

AppSettings(BaseModel)
  model_config = ConfigDict(extra="allow")  # preserve unknown keys for downgrade compat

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
```

Note: additional scalar fields added between v0.5.25 and v0.5.41 must be enumerated and added to `AppSettings` during implementation. The implementation plan will start by grepping for every key used in `load_settings().get(...)` across the codebase and adding each as a typed field with a sensible default.

**Error handling — per-field recovery:**

```
def load_settings() -> dict:
    try:
        raw = json.loads(CONFIG_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return AppSettings().model_dump()

    try:
        return AppSettings.model_validate(raw).model_dump()
    except ValidationError as e:
        # Per-field recovery: drop only the fields that failed
        bad_keys = {err["loc"][0] for err in e.errors() if err["loc"]}
        cleaned = {k: v for k, v in raw.items() if k not in bad_keys}
        for k in bad_keys:
            logger.warning("settings: dropped invalid field %r", k)
        try:
            return AppSettings.model_validate(cleaned).model_dump()
        except ValidationError:
            logger.warning("settings: full validation still failed, using defaults")
            return AppSettings().model_dump()
```

**Public API unchanged:** `load_settings()` still returns `dict`, `save_settings(dict)` still accepts `dict`. Internally, `save_settings` round-trips through `AppSettings.model_validate()` to strip anything that wouldn't survive a reload.

**`get_camera_settings` / `save_camera_settings` / `get_spatial_calibration` / `save_spatial_calibration`** — unchanged signatures, implementation updated to go through the model.

### 2. `wbb_golf/updater.py`

**New model:**

```
UpdateManifest(BaseModel)
  model_config = ConfigDict(extra="forbid")

  version: str          # validated as semver-like
  url: HttpUrl
  sha256: str           # validated: 64 hex chars
  size: int = Field(gt=0)
  released_at: datetime | None = None
  notes: str = ""
```

Semver validation via `@field_validator("version")` — regex check, not a full semver parse (we only need to compare with the app's own version string).
SHA-256 validation via `@field_validator("sha256")` — length and hex-char check.

**Error handling:** The existing `check_for_update()` function catches network errors and returns `None`. Wrap `UpdateManifest.model_validate()` in the same try/except: on `ValidationError`, log a WARNING with the error detail and return `None`. User sees nothing, log captures it, update check silently skips.

**Why this is a net win:** current `updater.py` does `data["url"]` / `data.get("sha256")` — a missing field crashes later in the download flow with an opaque error. With pydantic, parse failure is caught immediately and logged with which field was bad.

### 3. `wbb_golf/coach/benchmarks.py`

**New models (replacing existing `@dataclass` types):**

```
BenchmarkStat(BaseModel)
  mean: float
  std: float = 0.0

ForcePlateBenchmark(BaseModel)
  peak_pct_right_backswing: BenchmarkStat | None = None
  pct_left_at_impact: BenchmarkStat | None = None
  peak_force_bw: BenchmarkStat | None = None
  transition_duration_s: BenchmarkStat | None = None
  backswing_duration_s: BenchmarkStat | None = None
  downswing_duration_s: BenchmarkStat | None = None
  peak_cop_speed_mm_s: BenchmarkStat | None = None
  peak_torque_nm: BenchmarkStat | None = None

ClubBenchmark(BaseModel)
  club_speed_mph: BenchmarkStat | None = None
  ball_speed_mph: BenchmarkStat | None = None
  launch_angle_deg: BenchmarkStat | None = None
  spin_rpm: BenchmarkStat | None = None
  carry_yds: BenchmarkStat | None = None
  aoa_deg: BenchmarkStat | None = None
  smash_factor: BenchmarkStat | None = None

HandicapGroup(BaseModel)
  label: str
  handicap_range: tuple[int, int]
  clubs: dict[str, ClubBenchmark] = Field(default_factory=dict)
  force_plate: ForcePlateBenchmark | None = None

TourBenchmarkFile(BaseModel)
  gender: Literal["male", "female"] = "male"
  level: Literal["professional"]
  label: str
  clubs: dict[str, ClubBenchmark]
  force_plate: ForcePlateBenchmark | None = None

AmateurBenchmarkFile(BaseModel)
  gender: Literal["male", "female"]
  level: Literal["amateur"]
  handicap_groups: dict[str, HandicapGroup]
```

**Dispatch in `BenchmarkStore._load_file()`:** inspect `data["level"]` first, then validate as the appropriate model. Wrap in try/except `ValidationError`, log ERROR with file path + error detail, skip the file (same outcome as today's `JSONDecodeError` skip, but with a real message instead of silent `None` means).

**Public API of `BenchmarkStore` unchanged.** Internal dict-of-dict structures stay the same shape; they just get populated from validated models instead of hand-rolled `_parse_*` helpers. The `_parse_stat`, `_parse_force_plate`, `_parse_club` functions are deleted.

**Note:** `BenchmarkStat` and `ClubBenchmark` are still imported by `coach/comparison.py`, `coach/analyzer.py`, `coach/prompt_builder.py`, `coach/data_types.py`, and possibly UI modules. The pydantic versions must remain attribute-access-compatible with the old dataclasses (`.mean`, `.std`, `.club_speed_mph`, etc.) — they will be, since pydantic `BaseModel` exposes fields as attributes.

## Testing

### `tests/test_settings_config.py` (existing file, add cases)

- Unknown top-level keys are preserved across save/load (downgrade compat).
- Bad-type field (`audio_threshold = "not a number"`) is dropped, other fields survive.
- Completely corrupt JSON returns full defaults.
- Missing file returns full defaults.
- `camera_settings` nested model validates correctly.
- Round-trip: `save_settings(load_settings())` is idempotent.
- Unknown key in `camera_settings` value (e.g., extra `"foo": 1`) — decide: should this drop the whole camera entry or ignore the extra key? (Decision: ignore extra keys within `CameraSettings` — `extra="ignore"` on that nested model. Documented here so the test expects this behavior.)

### `tests/test_updater.py` (may not exist — create if needed)

- Valid manifest parses.
- Missing required field → `ValidationError`.
- Bad URL → `ValidationError`.
- Bad SHA-256 (wrong length, non-hex) → `ValidationError`.
- Extra field → `ValidationError` (forbid).
- `check_for_update()` returns `None` and logs warning on validation failure.

### `tests/test_benchmarks.py` (existing file, add cases)

- Valid `pga_tour.json` loads without errors.
- Valid `amateur_male.json` loads without errors.
- Malformed stat dict (`mean` missing) → file skipped with log.
- Missing `clubs` on tour file → file skipped with log.
- Wrong `level` value → file skipped with log.
- Public API return values unchanged for valid data (regression check against current behavior).

**Target:** all 470+ existing tests still pass + ~15 new tests.

## Backups

Per user request, before editing each of the three target files, copy it to `<file>.bak.<YYYYMMDD-HHMMSS>` alongside the original. These are uncommitted working copies — add `*.bak.*` to `.gitignore` if not already present. User deletes them when satisfied.

## Phasing

Per CLAUDE.md (max 5 files per phase, verify between):

- **Phase 1:** `wbb_golf/ui/settings_config.py` + `tests/test_settings_config.py` + backup. Run `python -m pytest tests/test_settings_config.py -v`. Stop for approval.
- **Phase 2:** `wbb_golf/updater.py` + `tests/test_updater.py` (create if missing) + backup. Run `python -m pytest tests/test_updater.py -v`. Stop for approval.
- **Phase 3:** `wbb_golf/coach/benchmarks.py` + `tests/test_benchmarks.py` + backup. Run full suite `python -m pytest tests/ -v` (benchmarks is imported by several coach/UI modules — full suite catches regressions). Stop for approval.
- **Phase 4:** Add `pydantic>=2.5` to `requirements.txt` and `pyproject.toml`. Verify `wbb_golf.spec` PyInstaller hooks handle `pydantic_core`. Smoke-test import. Stop for approval.

## Risks

1. **PyInstaller Windows build.** Pydantic v2 has a Rust extension (`pydantic_core`) which is usually auto-detected, but worth explicit verification in Phase 4. If it fails, add a `hiddenimports` entry to `wbb_golf.spec`. Mitigation: tag a v0.5.42-rc build and verify via GitHub Actions before releasing.
2. **Startup import cost.** Pydantic model class creation adds ~20–50ms to first import. Negligible for a desktop app but worth a sanity check.
3. **Silent callsite breakage for benchmarks.** If any callsite constructs `BenchmarkStat` or `ClubBenchmark` directly (not via load), pydantic's constructor signature matches the dataclass signature exactly (keyword args), so this should Just Work — but verify with grep before finalizing Phase 3.
4. **`save_settings()` round-trip stripping.** Current code writes any dict the caller hands it. After this change, writing a dict with a key that fails validation will drop that key. This is intentional (consistency with load) but could surprise a caller that was relying on storing arbitrary state. Mitigation: `extra="allow"` on `AppSettings` preserves unknown keys at the top level, so only type-invalid values are stripped, not unknown keys.

## What this does NOT touch

- 60Hz processing hot path
- Board/sensor dataclasses
- Camera/pose dataclasses
- Swing recording / replay dataclasses
- UI dataclasses (metric registry, review controller, etc.)
- Any existing test that passes today

## Follow-up beads (not this bead)

- Migrate `load_settings()` / `save_settings()` callsites to use the typed `AppSettings` model directly instead of `dict`. ~8 callsites.
- Model `spatial_calibrations` values as a proper pydantic model once the shape stabilizes.
- Model OBS overlay layout at `~/.config/shanktuary/overlay_layout.json` (separate boundary, same treatment as settings).
- Model any session export/import format if/when that ships.
