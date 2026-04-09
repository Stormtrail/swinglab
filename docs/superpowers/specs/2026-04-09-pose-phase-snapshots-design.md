# Pose Phase Snapshots + Benchmarks — Combined Design (Beads 2 + 3)

**Date:** 2026-04-09
**Status:** Approved (self-approved — user AFK, blanket permission granted)
**Depends on:** Bead 1.5 (`feat/pose-angles-catalog`) merged at `07190fa`

## Goal

Capture pose angles at each swing phase (address / transition / impact) and make them comparable to per-phase benchmarks via the existing `BenchmarkComparer` + `analysis.comparisons` pipeline.

## Discoveries from reading the code

Most of what Beads 2 and 3 need is already partially built:

1. **`SwingCoachCollector.feed_pose()`** already exists and already captures `spine_angle_at_address` and `spine_angle_at_impact` into `SwingSnapshot`. The pattern for per-phase pose capture is already established — I just extend it to cover all 19 pose metrics across 3 phases.
2. **`BenchmarkComparer.compare()`** in `coach/comparison.py` already produces `BenchmarkComparison` objects that feed `SwingAnalysis.comparisons`.
3. **Coach panel** (`coach_panel.py`) already iterates `analysis.comparisons` and renders each via `_BenchmarkBar`. **Zero new UI code is needed** — pose comparisons automatically appear in the existing benchmarks section when they're in the list.
4. **SwingPhase enum** has `ADDRESS, BACKSWING, TRANSITION, DOWNSWING, IMPACT, FOLLOW_THROUGH`. "Top of backswing" is the `TRANSITION` phase (backswing ends, downswing begins).
5. **Bead 3 does NOT require a new `show_pose_benchmarks` setting.** The existing `show_benchmarks` gate (force plate comparisons already gate on this) covers pose too. YAGNI — skip.

## Phases I'll snapshot

- **ADDRESS** — posture at setup (hip hinge, knee flex, spine)
- **TRANSITION** — "at top" equivalent (X-factor, arm-torso angles, lead wrist)
- **IMPACT** — delivery position (spine loss vs. address, weight shift)

## Non-goals

- Per-phase snapshots for force plate data (already captured differently)
- New UI widget for per-phase display (reusing `_BenchmarkBar`)
- Populating real benchmark numbers in JSON files — ship empty `pose_benchmarks` sections with a clear TODO comment. User can populate from literature (Kwon, Cheetham, Hellström, McNally) as a follow-up
- `show_pose_benchmarks` toggle — reuse existing `show_benchmarks`
- Modifying the legacy `spine_angle_deg` coach rules — they continue working against `snapshot.spine_angle_at_address` / `spine_angle_at_impact` which remain populated for backward compat

## Design

### 1. New `PoseAngleSnapshot` dataclass (`coach/data_types.py`)

A frozen dataclass holding all 19 pose metrics as `float | None`. Created once per snapshot phase:

```python
@dataclass
class PoseAngleSnapshot:
    """Pose angles captured at a specific swing phase."""
    hip_rotation_deg: float | None = None
    shoulder_rotation_deg: float | None = None
    x_factor_deg: float | None = None
    spine_angle_deg: float | None = None       # legacy
    spine_angle_vs_vertical_deg: float | None = None
    torso_forward_bend_deg: float | None = None
    torso_side_bend_deg: float | None = None
    pelvis_forward_bend_deg: float | None = None
    pelvis_side_bend_deg: float | None = None
    left_knee_flex_deg: float | None = None
    right_knee_flex_deg: float | None = None
    hip_hinge_deg: float | None = None
    left_arm_torso_angle_deg: float | None = None
    right_arm_torso_angle_deg: float | None = None
    left_elbow_angle_deg: float | None = None
    right_elbow_angle_deg: float | None = None
    left_wrist_angle_deg: float | None = None
    right_wrist_angle_deg: float | None = None
    com_sway_mm: float | None = None

    @classmethod
    def from_result(cls, result) -> "PoseAngleSnapshot":
        """Build from a GolfPoseResult."""
        return cls(
            hip_rotation_deg=result.hip_rotation_deg,
            shoulder_rotation_deg=result.shoulder_rotation_deg,
            x_factor_deg=result.x_factor_deg,
            spine_angle_deg=result.spine_angle_deg,
            spine_angle_vs_vertical_deg=result.spine_angle_vs_vertical_deg,
            torso_forward_bend_deg=result.torso_forward_bend_deg,
            torso_side_bend_deg=result.torso_side_bend_deg,
            pelvis_forward_bend_deg=result.pelvis_forward_bend_deg,
            pelvis_side_bend_deg=result.pelvis_side_bend_deg,
            left_knee_flex_deg=result.left_knee_flex_deg,
            right_knee_flex_deg=result.right_knee_flex_deg,
            hip_hinge_deg=result.hip_hinge_deg,
            left_arm_torso_angle_deg=result.left_arm_torso_angle_deg,
            right_arm_torso_angle_deg=result.right_arm_torso_angle_deg,
            left_elbow_angle_deg=result.left_elbow_angle_deg,
            right_elbow_angle_deg=result.right_elbow_angle_deg,
            left_wrist_angle_deg=result.left_wrist_angle_deg,
            right_wrist_angle_deg=result.right_wrist_angle_deg,
            com_sway_mm=result.com_sway_mm,
        )
```

Three new optional fields on `SwingSnapshot`:

```python
    # Per-phase pose snapshots (new in Bead 2)
    pose_at_address: PoseAngleSnapshot | None = None
    pose_at_top: PoseAngleSnapshot | None = None
    pose_at_impact: PoseAngleSnapshot | None = None
```

Legacy fields `spine_angle_at_address`, `spine_angle_at_impact`, `peak_x_factor`, `com_sway_mm_peak` stay on `SwingSnapshot` — coach rules depend on them. Both old and new fields coexist.

### 2. Extended `feed_pose()` in `coach/collector.py`

Change signature to accept the full `GolfPoseResult`:

```python
def feed_pose(self, phase: SwingPhase, result: "GolfPoseResult | None" = None,
              # Legacy kwargs kept for backward compat
              spine_angle: float | None = None,
              x_factor: float | None = None,
              com_sway_mm: float | None = None) -> None:
    """Feed pose data. Called when a new pose frame is processed.

    If *result* is provided, captures a PoseAngleSnapshot at each phase
    transition (ADDRESS, TRANSITION, IMPACT). Legacy scalar kwargs are
    still supported for callsites that don't have a full result.
    """
```

When `result` is not None and the phase is one of the three snapshot phases, store `PoseAngleSnapshot.from_result(result)` into `self._pose_at_address` / `_pose_at_top` / `_pose_at_impact`. Only store the FIRST snapshot per phase (don't overwrite on subsequent frames in the same phase). The first frame of a phase is the transition moment — that's the value we want.

Also extract `spine_angle` / `x_factor` / `com_sway_mm` from `result` when legacy kwargs are absent, so existing logic still runs.

At `_finalize()`, populate the three new `SwingSnapshot` fields.

### 3. main_window.py call site update

Change the existing call:
```python
self._coach_collector.feed_pose(
    self._swing_detector.phase,
    spine_angle=result.spine_angle_deg,
    x_factor=result.x_factor_deg,
    com_sway_mm=result.com_sway_mm,
)
```

to:
```python
self._coach_collector.feed_pose(
    self._swing_detector.phase,
    result=result,
)
```

The new signature defaults legacy kwargs to `None` and extracts them from `result` when provided.

### 4. Pose benchmarks on pydantic models (`coach/benchmarks.py`)

Add a nested optional field to the tour/amateur file schemas:

```python
class PosePhaseBenchmark(BaseModel):
    """Per-metric benchmarks for one swing phase."""
    model_config = ConfigDict(extra="ignore")

    # All 19 metrics optional — populate only what literature supports.
    hip_rotation: BenchmarkStat | None = None
    shoulder_rotation: BenchmarkStat | None = None
    x_factor: BenchmarkStat | None = None
    spine_angle: BenchmarkStat | None = None
    spine_vs_vertical: BenchmarkStat | None = None
    torso_forward_bend: BenchmarkStat | None = None
    torso_side_bend: BenchmarkStat | None = None
    pelvis_forward_bend: BenchmarkStat | None = None
    pelvis_side_bend: BenchmarkStat | None = None
    left_knee_flex: BenchmarkStat | None = None
    right_knee_flex: BenchmarkStat | None = None
    hip_hinge: BenchmarkStat | None = None
    left_arm_torso: BenchmarkStat | None = None
    right_arm_torso: BenchmarkStat | None = None
    left_elbow: BenchmarkStat | None = None
    right_elbow: BenchmarkStat | None = None
    left_wrist: BenchmarkStat | None = None
    right_wrist: BenchmarkStat | None = None
    com_sway: BenchmarkStat | None = None


class PoseBenchmarks(BaseModel):
    """Pose benchmarks keyed by phase."""
    model_config = ConfigDict(extra="ignore")

    address: PosePhaseBenchmark | None = None
    top: PosePhaseBenchmark | None = None
    impact: PosePhaseBenchmark | None = None
```

Add optional field to `TourBenchmarkFile`:
```python
    pose_benchmarks: PoseBenchmarks | None = None
```

Add to `HandicapGroup` (amateur):
```python
    pose_benchmarks: PoseBenchmarks | None = None
```

New storage in `BenchmarkStore`:
```python
self._tour_pose: dict[str, PoseBenchmarks] = {}      # label -> PoseBenchmarks
self._amateur_pose: dict[str, dict[str, PoseBenchmarks]] = {}  # gender -> group -> PoseBenchmarks
```

Populated inside `_load_file()` alongside the existing force plate storage. New lookup method:

```python
def get_pose_benchmark(self, gender: str, handicap: int | None,
                       phase: str, metric: str) -> tuple[str, BenchmarkStat | None]:
    """Get pose benchmark for (phase, metric) using same fallback logic as force plate."""
```

Returns `("", None)` when nothing is populated — fully gracefully.

### 5. Empty pose sections in 4 JSON files

Add an empty `pose_benchmarks` stub to each of:
- `wbb_golf/coach/data/pga_tour.json`
- `wbb_golf/coach/data/lpga_tour.json`
- Each handicap group in `wbb_golf/coach/data/amateur_male.json`
- Each handicap group in `wbb_golf/coach/data/amateur_female.json`

Example added to `pga_tour.json`:

```json
"pose_benchmarks": {
    "_TODO": "Populate with published per-phase benchmarks from biomechanics literature (Kwon, Cheetham, Hellström, McNally). All fields optional — leave as null until validated.",
    "address": null,
    "top": null,
    "impact": null
}
```

Because the pydantic models use `extra="ignore"`, the `_TODO` key is silently dropped at parse time. The `null` values for phases are valid (field is `PosePhaseBenchmark | None = None`).

**Rationale for empty sections:** Shipping made-up benchmark numbers would be dishonest. Shipping empty sections with a clear TODO is honest infrastructure — the lookup returns `None`, no comparisons are generated, the coach panel simply doesn't show pose benchmarks. When the user populates real numbers, pose comparisons appear automatically.

### 6. Pose comparisons in `BenchmarkComparer.compare()`

Extend the existing method to add pose comparisons AFTER force plate comparisons. New method `_compare_pose()`:

```python
def _compare_pose(self, snapshot: SwingSnapshot,
                  gender: str, handicap: int) -> list[BenchmarkComparison]:
    results = []
    for phase_name, snap in (
        ("address", snapshot.pose_at_address),
        ("top", snapshot.pose_at_top),
        ("impact", snapshot.pose_at_impact),
    ):
        if snap is None:
            continue
        for metric_key, attr_name, label_prefix in _POSE_METRIC_COMPARE_LIST:
            value = getattr(snap, attr_name, None)
            if value is None:
                continue
            group, stat = self._store.get_pose_benchmark(
                gender, handicap, phase_name, metric_key)
            if stat is None:
                continue
            full_label = f"{label_prefix} @ {phase_name.title()}"
            full_metric = f"{metric_key}_at_{phase_name}"
            comp = _compare_stat(full_metric, full_label, value, stat, group)
            if comp is not None:
                results.append(comp)
    return results
```

Where `_POSE_METRIC_COMPARE_LIST` is a module-level list of `(registry_key, snapshot_attr, display_label)` tuples — the "interesting" pose metrics to compare (not all 19; focus on the ~6 that coaches care about: x_factor, hip_hinge, spine_vs_vertical, left_knee_flex, right_knee_flex, left_arm_torso).

Called from the existing `compare()` method after the force plate block:

```python
results.extend(self._compare_pose(snapshot, gender, handicap))
return results
```

Since all pose benchmarks are currently empty, `_compare_pose()` returns `[]` in practice. But the infrastructure is in place — the moment a user populates `pose_benchmarks` in their JSON, the comparisons appear in the UI.

## File list (10 total)

**Bead 2 — Phase snapshots (4 files):**
1. `wbb_golf/coach/data_types.py` — add `PoseAngleSnapshot`, 3 fields on `SwingSnapshot`
2. `wbb_golf/coach/collector.py` — extend `feed_pose()` signature + per-phase capture logic
3. `wbb_golf/ui/main_window.py` — update the single `feed_pose(...)` call site
4. `tests/test_coach_session.py` OR new `tests/test_coach_collector.py` — tests for phase snapshotting

**Bead 3 — Benchmarks (6 files):**
5. `wbb_golf/coach/benchmarks.py` — new pydantic classes, storage, lookup method
6. `wbb_golf/coach/data/pga_tour.json` — empty `pose_benchmarks` stub
7. `wbb_golf/coach/data/lpga_tour.json` — empty `pose_benchmarks` stub
8. `wbb_golf/coach/data/amateur_male.json` — empty `pose_benchmarks` stub per handicap group
9. `wbb_golf/coach/data/amateur_female.json` — empty `pose_benchmarks` stub per handicap group
10. `wbb_golf/coach/comparison.py` — `_compare_pose()` method + `_POSE_METRIC_COMPARE_LIST`
11. `tests/test_coach_benchmarks.py` — pose benchmark lookup tests

## Testing

**Bead 2 tests** (new or extend `test_coach_session.py`):
- `feed_pose` with a full result at ADDRESS phase populates `_pose_at_address`
- Subsequent ADDRESS frames don't overwrite (first-frame sticks)
- Phase transitions capture TRANSITION and IMPACT snapshots
- Legacy scalar kwargs still work (no `result` passed)
- `_finalize()` populates `pose_at_address/top/impact` on the snapshot
- `PoseAngleSnapshot.from_result()` copies all 19 fields

**Bead 3 tests** (extend `test_coach_benchmarks.py`):
- Pose benchmark file with address/top/impact populated loads and queries correctly
- File with empty `pose_benchmarks: null` loads fine (returns None on lookup)
- `get_pose_benchmark(gender, handicap, phase, metric)` returns `("", None)` when no data
- `BenchmarkComparer._compare_pose()` returns empty list when all benchmarks are empty (current state)
- `BenchmarkComparer._compare_pose()` returns a comparison when snapshot + benchmarks both populated (use a test fixture with a fake populated PoseBenchmarks)

Target: ~12 new tests combined. Full suite must stay green (661+).

## Phasing

**Phase A (Bead 2):** data_types.py + collector.py + main_window.py + Bead 2 tests — 4 files
**Phase B (Bead 3 schema):** benchmarks.py + 4 JSON files — 5 files
**Phase C (Bead 3 comparisons):** comparison.py + Bead 3 tests — 2 files

Three phases, ≤5 files each.

## Backups

Standard per-file backups at each phase.

## Risks

1. **`PoseAngleSnapshot.from_result()` drift.** If a new pose field is added to `GolfPoseResult` in the future but not to `PoseAngleSnapshot` or `from_result()`, snapshots silently lose that field. Mitigation: add a test that enumerates `GolfPoseResult.__dataclass_fields__` and asserts the corresponding `_deg` fields exist on `PoseAngleSnapshot`. This forces the two to stay in sync.

2. **First-frame snapshot may not be the transition moment.** For ADDRESS the first frame is fine (start of collection). For TRANSITION the first frame is the moment backswing ends — which is usually exactly when the user wants "top of backswing" (since TRANSITION IS that moment by definition). For IMPACT the first frame is the moment ball contact is detected. All three are semantically correct.

3. **Legacy `feed_pose` callers.** Only one call site exists (`main_window.py`). The new signature is backward compatible (`result` is optional) so no other call sites break. Tests verify legacy call pattern still works.

4. **Empty benchmark JSONs.** Users may read the JSON files and wonder why pose sections are empty. Mitigation: the `_TODO` key in each file carries the explanation.

5. **`BenchmarkComparison.metric` namespace collision.** Currently uses flat keys like `"club_speed"`. Pose comparisons use `"x_factor_at_top"` etc. — namespaced by phase suffix. No collision risk.

## Out of scope

- **Populating real benchmark numbers** (separate research task)
- **Phase-aware pose overlay** (showing "X-factor @ Top: 38°" on the video overlay itself — current overlay shows live values; phase values only appear in the post-swing coach panel)
- **Pose-specific coach rules** (e.g., "excessive knee flex loss" rule) — follow-up bead when benchmarks are populated
- **Per-phase pose charts** (pyqtgraph plot of pose angle vs. time with phase markers) — follow-up
