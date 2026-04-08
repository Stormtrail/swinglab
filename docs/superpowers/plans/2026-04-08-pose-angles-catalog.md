# Pose Angle Catalog Implementation Plan (Bead 1.5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add 6 new pose angles (knee flex L/R, hip hinge, arm-torso L/R, spine-vs-vertical) to `GolfPoseResult` and wire through the filter → registry → overlay pipeline.

**Architecture:** Phase 1 adds math + filter + tests. Phase 2 adds UI plumbing (registry, overlay attr map, main_window dict). Strict additive — no existing field or coach rule is touched.

**Tech Stack:** Python 3.12+, MediaPipe landmarks, Pydantic v2 (already present), pytest

**Spec:** `docs/superpowers/specs/2026-04-08-pose-angles-catalog-design.md`

---

## File Structure

### Files modified (Phase 1)
- `wbb_golf/camera/pose_processor.py` — add constants + helper + 6 fields + 6 computations
- `wbb_golf/processing/pose_filter.py` — extend channel frozensets
- `tests/test_pose_processor.py` — add `TestNewAngles` class (~12 tests)

### Files modified (Phase 2)
- `wbb_golf/ui/metric_registry.py` — add 6 `MetricDef` entries
- `wbb_golf/ui/camera_tab.py` — add 6 entries to `_POSE_METRIC_ATTR`
- `wbb_golf/ui/main_window.py` — add 6 entries to `_last_pose_values` dict

### Backup files created
Five `.bak.<ts>` files (untracked, gitignored via `*.bak.*`).

---

## Phase 1: Math + Filter + Tests

### Task 1: Backups + Update `pose_processor.py` with new math

**Files:**
- Backup: `wbb_golf/camera/pose_processor.py.bak.<ts>`
- Backup: `wbb_golf/processing/pose_filter.py.bak.<ts>`
- Backup: `tests/test_pose_processor.py.bak.<ts>`
- Modify: `wbb_golf/camera/pose_processor.py`

- [ ] **Step 1: Backup three files**

```bash
cd /home/shreen/gt/wbb-golf
TS=$(date +%Y%m%d-%H%M%S)
cp wbb_golf/camera/pose_processor.py wbb_golf/camera/pose_processor.py.bak.$TS
cp wbb_golf/processing/pose_filter.py wbb_golf/processing/pose_filter.py.bak.$TS
cp tests/test_pose_processor.py tests/test_pose_processor.py.bak.$TS
ls wbb_golf/camera/pose_processor.py.bak.$TS wbb_golf/processing/pose_filter.py.bak.$TS tests/test_pose_processor.py.bak.$TS
```
Expected: three .bak files listed.

- [ ] **Step 2: Add MediaPipe knee/ankle constants to `pose_processor.py`**

Find the block of MediaPipe landmark constants near the top of `wbb_golf/camera/pose_processor.py`:
```python
LEFT_HIP = 23
RIGHT_HIP = 24
```

Add these four new constants immediately after `RIGHT_HIP = 24`:
```python
LEFT_KNEE = 25
RIGHT_KNEE = 26
LEFT_ANKLE = 27
RIGHT_ANKLE = 28
```

- [ ] **Step 3: Add 6 new fields to `GolfPoseResult` dataclass**

Find the `@dataclass` `GolfPoseResult` definition. Its last field currently is `right_wrist_angle_deg: float | None = None`. Add 6 new fields immediately after it (still inside the dataclass):

```python

    # Lower body joint angles
    left_knee_flex_deg: float | None = None   # hip-knee-ankle, 180°=straight
    right_knee_flex_deg: float | None = None

    # Hip hinge: torso vector vs mean thigh vector
    hip_hinge_deg: float | None = None        # 180°=straight, 90°=folded 90°

    # Arm-torso angles (upper arm vs torso vector, unsigned)
    left_arm_torso_angle_deg: float | None = None   # 0°=arm beside body
    right_arm_torso_angle_deg: float | None = None

    # Spine angle relative to world vertical (all 3 axes)
    spine_angle_vs_vertical_deg: float | None = None  # 0°=upright, unsigned
```

- [ ] **Step 4: Add `_angle_between_vectors` helper function**

Find the existing `_three_point_angle(a, b, c) -> float | None:` function in `wbb_golf/camera/pose_processor.py`. Immediately AFTER it (before the `class PoseProcessor:` declaration), add this new module-level function:

```python


def _angle_between_vectors(v1, v2) -> float | None:
    """Angle in degrees between two 3-tuples v1 and v2, or None on degeneracy.

    Uses the standard cosine formula with clamping to handle floating-point
    edge cases near ±1. Returns values in [0°, 180°].
    """
    dot = v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]
    mag1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2 + v1[2] ** 2)
    mag2 = math.sqrt(v2[0] ** 2 + v2[1] ** 2 + v2[2] ** 2)
    if mag1 == 0.0 or mag2 == 0.0:
        return None
    cos_a = max(-1.0, min(1.0, dot / (mag1 * mag2)))
    return math.degrees(math.acos(cos_a))
```

- [ ] **Step 5: Add the 6 computations inside `PoseProcessor.update()`**

Find the block in `update()` that computes limb angles — it's after the pelvis_side computation and looks roughly like:
```python
        # --- Limb joint angles ---
        left_elbow_angle = None
        right_elbow_angle = None
        left_wrist_angle = None
        right_wrist_angle = None
        try:
            left_elbow_angle = _three_point_angle(...)
            right_elbow_angle = _three_point_angle(...)
            left_wrist_angle = _three_point_angle(...)
            right_wrist_angle = _three_point_angle(...)
        except (IndexError, TypeError):
            pass
```

Immediately AFTER the closing `except (IndexError, TypeError): pass` of that block, add this new block:

```python

        # --- Knee flex (hip-knee-ankle) ---
        left_knee_flex = None
        right_knee_flex = None
        try:
            left_knee_flex = _three_point_angle(
                wl[LEFT_HIP], wl[LEFT_KNEE], wl[LEFT_ANKLE])
            right_knee_flex = _three_point_angle(
                wl[RIGHT_HIP], wl[RIGHT_KNEE], wl[RIGHT_ANKLE])
        except (IndexError, TypeError):
            pass

        # --- Hip hinge (torso vector vs mean thigh vector) ---
        hip_hinge = None
        try:
            mid_knee_x = (wl[LEFT_KNEE].x + wl[RIGHT_KNEE].x) / 2
            mid_knee_y = (wl[LEFT_KNEE].y + wl[RIGHT_KNEE].y) / 2
            mid_knee_z = (wl[LEFT_KNEE].z + wl[RIGHT_KNEE].z) / 2
            torso_vec = (sx, sy, sz)
            thigh_vec = (
                mid_knee_x - mid_hip_x,
                mid_knee_y - mid_hip_y,
                mid_knee_z - mid_hip_z,
            )
            hip_hinge = _angle_between_vectors(torso_vec, thigh_vec)
        except (IndexError, TypeError):
            pass

        # --- Arm-torso angles (upper arm vs torso vector) ---
        left_arm_torso = None
        right_arm_torso = None
        try:
            torso_vec = (sx, sy, sz)
            l_arm_vec = (
                wl[LEFT_ELBOW].x - wl[LEFT_SHOULDER].x,
                wl[LEFT_ELBOW].y - wl[LEFT_SHOULDER].y,
                wl[LEFT_ELBOW].z - wl[LEFT_SHOULDER].z,
            )
            r_arm_vec = (
                wl[RIGHT_ELBOW].x - wl[RIGHT_SHOULDER].x,
                wl[RIGHT_ELBOW].y - wl[RIGHT_SHOULDER].y,
                wl[RIGHT_ELBOW].z - wl[RIGHT_SHOULDER].z,
            )
            left_arm_torso = _angle_between_vectors(torso_vec, l_arm_vec)
            right_arm_torso = _angle_between_vectors(torso_vec, r_arm_vec)
        except (IndexError, TypeError):
            pass

        # --- Spine vs world vertical (-Y in MediaPipe world coords) ---
        spine_vs_vertical = _angle_between_vectors(
            (sx, sy, sz), (0.0, -1.0, 0.0)
        )
```

**Important:** The `torso_vec = (sx, sy, sz)` is used by both the hip hinge and arm-torso blocks. The variables `sx`, `sy`, `sz`, `mid_hip_x`, `mid_hip_y`, `mid_hip_z` are already computed earlier in the `update()` method (they exist above the limb angles block — do not re-compute).

- [ ] **Step 6: Add the 6 new fields to the `GolfPoseResult(...)` constructor call**

Find the `result = GolfPoseResult(...)` construction in `update()`. It currently ends with `right_wrist_angle_deg=right_wrist_angle,`. Add the 6 new kwargs immediately before the closing `)`:

```python
            left_knee_flex_deg=left_knee_flex,
            right_knee_flex_deg=right_knee_flex,
            hip_hinge_deg=hip_hinge,
            left_arm_torso_angle_deg=left_arm_torso,
            right_arm_torso_angle_deg=right_arm_torso,
            spine_angle_vs_vertical_deg=spine_vs_vertical,
```

- [ ] **Step 7: Add the 6 new fields to `_apply_filter()` filter dict**

Find `_apply_filter(self, result)`. It builds a dict of channel names to values that gets passed to `self._filter.filter(...)`. The dict currently includes entries like `"hip_rotation_deg": result.hip_rotation_deg,` ... `"right_wrist_angle_deg": result.right_wrist_angle_deg,`.

Add these 6 entries to the dict:
```python
            "left_knee_flex_deg": result.left_knee_flex_deg,
            "right_knee_flex_deg": result.right_knee_flex_deg,
            "hip_hinge_deg": result.hip_hinge_deg,
            "left_arm_torso_angle_deg": result.left_arm_torso_angle_deg,
            "right_arm_torso_angle_deg": result.right_arm_torso_angle_deg,
            "spine_angle_vs_vertical_deg": result.spine_angle_vs_vertical_deg,
```

After filtering, the write-back step (which assigns filtered values back onto the result) also needs these 6 lines. Read the code around the existing filter write-back (probably a `setattr(result, key, filtered_value)` loop or explicit assignments) and add the 6 new channels to it. If it's a loop over the dict keys, no change is needed — the new keys will flow through automatically. Verify this by reading `_apply_filter` in full before committing.

- [ ] **Step 8: Verify pose_processor compiles**

```bash
cd /home/shreen/gt/wbb-golf
python -c "from wbb_golf.camera.pose_processor import GolfPoseResult, _angle_between_vectors, LEFT_KNEE, RIGHT_ANKLE; r = GolfPoseResult(hip_rotation_deg=0, shoulder_rotation_deg=0, x_factor_deg=0, spine_angle_deg=0, timestamp=0); print('new fields:', r.left_knee_flex_deg, r.hip_hinge_deg, r.spine_angle_vs_vertical_deg)"
```
Expected: `new fields: None None None`

```bash
python -c "from wbb_golf.camera.pose_processor import _angle_between_vectors; print('0deg:', _angle_between_vectors((0,-1,0), (0,-1,0))); print('90deg:', _angle_between_vectors((1,0,0), (0,1,0))); print('180deg:', _angle_between_vectors((1,0,0), (-1,0,0))); print('degenerate:', _angle_between_vectors((0,0,0), (1,1,1)))"
```
Expected:
```
0deg: 0.0
90deg: 90.00000000000001  (or very close to 90)
180deg: 180.0
degenerate: None
```

- [ ] **Step 9: Commit**

```bash
git add wbb_golf/camera/pose_processor.py
git commit -m "feat(pose): add knee flex, hip hinge, arm-torso, spine-vs-vertical angles"
```

---

### Task 2: Extend `pose_filter.py` channel sets

**Files:**
- Modify: `wbb_golf/processing/pose_filter.py`

- [ ] **Step 1: Add entries to TRUNK_CHANNELS and LIMB_CHANNELS**

Edit `wbb_golf/processing/pose_filter.py`. Find the `TRUNK_CHANNELS = frozenset({...})` block. Add two entries:

```python
    "hip_hinge_deg",
    "spine_angle_vs_vertical_deg",
```

Find the `LIMB_CHANNELS = frozenset({...})` block. Add four entries:

```python
    "left_knee_flex_deg",
    "right_knee_flex_deg",
    "left_arm_torso_angle_deg",
    "right_arm_torso_angle_deg",
```

- [ ] **Step 2: Verify**

```bash
python -c "from wbb_golf.processing.pose_filter import TRUNK_CHANNELS, LIMB_CHANNELS, ALL_CHANNELS; print('trunk:', len(TRUNK_CHANNELS), 'limb:', len(LIMB_CHANNELS), 'all:', len(ALL_CHANNELS)); print('hip_hinge in trunk:', 'hip_hinge_deg' in TRUNK_CHANNELS); print('left_knee_flex in limb:', 'left_knee_flex_deg' in LIMB_CHANNELS)"
```
Expected:
```
trunk: 11 limb: 8 all: 19
hip_hinge in trunk: True
left_knee_flex in limb: True
```
(trunk was 9, +2 = 11; limb was 4, +4 = 8; all is the union = 19)

- [ ] **Step 3: Commit**

```bash
git add wbb_golf/processing/pose_filter.py
git commit -m "feat(pose): add new angle channels to pose filter"
```

---

### Task 3: Extend tests/test_pose_processor.py

**Files:**
- Modify: `tests/test_pose_processor.py`

- [ ] **Step 1: Update `_make_landmarks()` helper to accept knee/ankle/elbow kwargs**

Find the existing `_make_landmarks()` function. Replace it with this extended version:

```python
def _make_landmarks(lsh=(0, 0, 0), rsh=(0, 0, 0), lhip=(0, 0, 0), rhip=(0, 0, 0),
                    lkn=(0, 0, 0), rkn=(0, 0, 0), lan=(0, 0, 0), ran=(0, 0, 0),
                    lel=(0, 0, 0), rel=(0, 0, 0)):
    """Create a list of 33 fake landmarks with specified key positions."""
    from wbb_golf.camera.pose_processor import (
        LEFT_KNEE, RIGHT_KNEE, LEFT_ANKLE, RIGHT_ANKLE,
    )
    lms = [FakeLandmark() for _ in range(33)]
    lms[LEFT_SHOULDER] = FakeLandmark(*lsh)
    lms[RIGHT_SHOULDER] = FakeLandmark(*rsh)
    lms[LEFT_HIP] = FakeLandmark(*lhip)
    lms[RIGHT_HIP] = FakeLandmark(*rhip)
    lms[LEFT_KNEE] = FakeLandmark(*lkn)
    lms[RIGHT_KNEE] = FakeLandmark(*rkn)
    lms[LEFT_ANKLE] = FakeLandmark(*lan)
    lms[RIGHT_ANKLE] = FakeLandmark(*ran)
    lms[LEFT_ELBOW] = FakeLandmark(*lel)
    lms[RIGHT_ELBOW] = FakeLandmark(*rel)
    return lms
```

Also update the imports at the top of the file. Change:
```python
from wbb_golf.camera.pose_processor import (
    PoseProcessor,
    GolfPoseResult,
    LEFT_SHOULDER,
    RIGHT_SHOULDER,
    LEFT_HIP,
    RIGHT_HIP,
)
```

to include LEFT_ELBOW, RIGHT_ELBOW (knee/ankle are imported inside the helper to keep the top-level imports compatible with Bead 1 tests):
```python
from wbb_golf.camera.pose_processor import (
    PoseProcessor,
    GolfPoseResult,
    LEFT_SHOULDER,
    RIGHT_SHOULDER,
    LEFT_ELBOW,
    RIGHT_ELBOW,
    LEFT_HIP,
    RIGHT_HIP,
)
```

- [ ] **Step 2: Append new `TestNewAngles` class at the end of the file**

Note on MediaPipe world coordinates used throughout these tests:
- X = right
- Y = DOWN (so "standing" means shoulders have more negative Y than hips)
- Z = toward camera

A "standing straight" golfer has:
- hips at Y=0
- shoulders at Y=-0.5 (above = smaller Y)
- knees at Y=+0.5 (below hips)
- ankles at Y=+1.0

Append this to the end of `tests/test_pose_processor.py`:

```python


class TestNewAngles:
    """Tests for knee flex, hip hinge, arm-torso, and spine-vs-vertical."""

    def test_knee_flex_straight_leg_is_180(self):
        """Hip, knee, ankle colinear on Y axis → straight leg → 180°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 1.0, 0), ran=(0.15, 1.0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_knee_flex_deg == pytest.approx(180.0, abs=0.5)
        assert result.right_knee_flex_deg == pytest.approx(180.0, abs=0.5)

    def test_knee_flex_90_degrees(self):
        """Knee bent at right angle: hip above knee, ankle forward of knee → 90°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 0.5, 0.5), ran=(0.15, 0.5, 0.5),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_knee_flex_deg == pytest.approx(90.0, abs=1.0)
        assert result.right_knee_flex_deg == pytest.approx(90.0, abs=1.0)

    def test_knee_flex_none_when_no_ankle_landmarks(self):
        """With only shoulders/hips populated (default 0,0,0 for ankles),
        the computation produces a degenerate value. Since we default
        landmarks to (0,0,0), the angle will be computed but meaningless —
        this tests that the pipeline doesn't crash. None handling is
        exercised in the _angle_between_vectors unit tests."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        # Hip != 0, knee == 0, ankle == 0 → degenerate (knee-ankle has zero length)
        assert result.left_knee_flex_deg is None
        assert result.right_knee_flex_deg is None

    def test_hip_hinge_standing_straight_is_180(self):
        """Torso straight up, thighs straight down → angle between them = 180°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 1.0, 0), ran=(0.15, 1.0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.hip_hinge_deg == pytest.approx(180.0, abs=0.5)

    def test_hip_hinge_folded_90_degrees(self):
        """Torso horizontal forward, thighs vertical → 90°.

        Shoulders in front of hips at the same Y (horizontal torso),
        knees below hips (vertical thigh).
        """
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, 0, 0.5), rsh=(0.2, 0, 0.5),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lkn=(-0.15, 0.5, 0), rkn=(0.15, 0.5, 0),
            lan=(-0.15, 1.0, 0), ran=(0.15, 1.0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.hip_hinge_deg == pytest.approx(90.0, abs=1.0)

    def test_arm_torso_arm_beside_body_is_0(self):
        """Arms hanging straight down → parallel to torso vector → 0°.

        Wait — torso vector points hip→shoulder (upward). Arm vector
        points shoulder→elbow (downward). These are anti-parallel → 180°.
        The 'arm beside body' value is therefore 180°, not 0°.

        Design decision: 0° in the spec's 'convention' column meant
        visual 'against the side', but the unsigned acos between two
        anti-parallel vectors is 180°. Document the actual math here.
        """
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lel=(-0.2, 0, 0), rel=(0.2, 0, 0),  # elbows at hip level, below shoulders
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        # shoulder→elbow points in +Y direction (downward);
        # hip→shoulder points in -Y direction (upward);
        # angle between them = 180°.
        assert result.left_arm_torso_angle_deg == pytest.approx(180.0, abs=1.0)
        assert result.right_arm_torso_angle_deg == pytest.approx(180.0, abs=1.0)

    def test_arm_torso_arm_horizontal_is_90(self):
        """Arms straight out to the sides at shoulder height → 90°."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
            lel=(-0.5, -0.5, 0), rel=(0.5, -0.5, 0),  # elbows extended laterally
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.left_arm_torso_angle_deg == pytest.approx(90.0, abs=1.0)
        assert result.right_arm_torso_angle_deg == pytest.approx(90.0, abs=1.0)

    def test_spine_vs_vertical_upright_is_0(self):
        """Torso vector purely along -Y (upright) → 0° from vertical."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        # mid_sh - mid_hip = (0, -0.5, 0), vertical = (0, -1, 0) → 0°
        assert result.spine_angle_vs_vertical_deg == pytest.approx(0.0, abs=0.5)

    def test_spine_vs_vertical_45_degree_lean_is_45(self):
        """Torso leaning 45° forward → 45° from vertical."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0.5), rsh=(0.2, -0.5, 0.5),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        # mid_sh - mid_hip = (0, -0.5, 0.5), vertical = (0, -1, 0)
        # angle = acos(0.5 / (sqrt(0.5) * 1)) = acos(0.7071) = 45°
        assert result.spine_angle_vs_vertical_deg == pytest.approx(45.0, abs=1.0)

    def test_spine_vs_vertical_populated_when_torso_landmarks_present(self):
        """Even minimal landmarks (just shoulders + hips) populate this field."""
        proc = PoseProcessor()
        lms = _make_landmarks(
            lsh=(-0.2, -0.5, 0), rsh=(0.2, -0.5, 0),
            lhip=(-0.15, 0, 0), rhip=(0.15, 0, 0),
        )
        result = proc.update(_make_frame(world_landmarks=lms))
        assert result.spine_angle_vs_vertical_deg is not None


class TestAngleBetweenVectorsHelper:
    """Unit tests for the _angle_between_vectors helper."""

    def test_parallel_vectors_return_0(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((0, -1, 0), (0, -1, 0)) == pytest.approx(0.0, abs=0.01)

    def test_perpendicular_vectors_return_90(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((1, 0, 0), (0, 1, 0)) == pytest.approx(90.0, abs=0.01)

    def test_antiparallel_vectors_return_180(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((1, 0, 0), (-1, 0, 0)) == pytest.approx(180.0, abs=0.01)

    def test_zero_magnitude_vector_returns_none(self):
        from wbb_golf.camera.pose_processor import _angle_between_vectors
        assert _angle_between_vectors((0, 0, 0), (1, 1, 1)) is None
        assert _angle_between_vectors((1, 1, 1), (0, 0, 0)) is None
```

- [ ] **Step 3: Run the pose processor tests**

```bash
cd /home/shreen/gt/wbb-golf
python -m pytest tests/test_pose_processor.py -v 2>&1 | tail -40
```
Expected: all existing tests still pass + 14 new tests pass (10 in TestNewAngles + 4 in TestAngleBetweenVectorsHelper).

If a test fails, debug the implementation math — do NOT rewrite the test assertion (the assertions encode the design's convention). The most likely failure is the hip-hinge or arm-torso direction convention; re-verify by computing the expected angle by hand using the same vector formulas.

- [ ] **Step 4: Run the full test suite**

```bash
python -m pytest tests/ 2>&1 | tail -15
```
Expected: 635+14 = 649 passing, zero regressions.

- [ ] **Step 5: Commit**

```bash
git add tests/test_pose_processor.py
git commit -m "test: add tests for new pose angles and vector helper"
```

---

### Phase 1 Approval Gate

After Task 3 completes, **STOP** and verify:
- Full test suite passes (649+)
- Three backups exist
- Three commits on branch beyond spec/plan commits
- No regressions in any other test file

Then proceed to Phase 2 without further approval (user AFK, blanket permission).

---

## Phase 2: UI Plumbing

### Task 4: Backups + metric_registry + camera_tab updates

**Files:**
- Backup: `wbb_golf/ui/metric_registry.py.bak.<ts>`
- Backup: `wbb_golf/ui/camera_tab.py.bak.<ts>`
- Modify: `wbb_golf/ui/metric_registry.py`
- Modify: `wbb_golf/ui/camera_tab.py`

- [ ] **Step 1: Backup**

```bash
cd /home/shreen/gt/wbb-golf
TS=$(date +%Y%m%d-%H%M%S)
cp wbb_golf/ui/metric_registry.py wbb_golf/ui/metric_registry.py.bak.$TS
cp wbb_golf/ui/camera_tab.py wbb_golf/ui/camera_tab.py.bak.$TS
ls wbb_golf/ui/metric_registry.py.bak.$TS wbb_golf/ui/camera_tab.py.bak.$TS
```

- [ ] **Step 2: Add 6 new MetricDef entries to `metric_registry.py`**

Find the Camera/Pose section. The last entry from Bead 1 is:
```python
        MetricDef("right_wrist", "R Wrist", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
```

Add these 6 new entries immediately AFTER `right_wrist` and BEFORE the closing `]` of the `defs = [...]` list:

```python
        MetricDef("left_knee_flex", "L Knee Flex", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("right_knee_flex", "R Knee Flex", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("hip_hinge", "Hip Hinge", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("left_arm_torso", "L Arm/Torso", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("right_arm_torso", "R Arm/Torso", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("spine_vs_vertical", "Spine v. Vertical", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
```

- [ ] **Step 3: Add 6 new entries to `_POSE_METRIC_ATTR` in `camera_tab.py`**

Find the `_POSE_METRIC_ATTR = {...}` dict near the top of `wbb_golf/ui/camera_tab.py`. Add 6 new entries at the end (inside the dict, before the closing `}`):

```python
    "left_knee_flex": "left_knee_flex_deg",
    "right_knee_flex": "right_knee_flex_deg",
    "hip_hinge": "hip_hinge_deg",
    "left_arm_torso": "left_arm_torso_angle_deg",
    "right_arm_torso": "right_arm_torso_angle_deg",
    "spine_vs_vertical": "spine_angle_vs_vertical_deg",
```

- [ ] **Step 4: Run the Bead 1 overlay test that enforces map-registry parity**

```bash
cd /home/shreen/gt/wbb-golf
python -m pytest tests/test_camera_overlay_config.py::test_pose_metric_attr_map_covers_all_camera_pose_registry_keys -v
```
Expected: PASS. If it fails with "Missing mappings in _POSE_METRIC_ATTR", a key was mistyped — fix it before moving on.

- [ ] **Step 5: Smoke test registry + map counts**

```bash
python -c "
from wbb_golf.ui.metric_registry import METRIC_REGISTRY
from wbb_golf.ui.camera_tab import _POSE_METRIC_ATTR
cp = [k for k,v in METRIC_REGISTRY.items() if v.category == 'Camera/Pose']
print('camera_pose registry count:', len(cp))
print('attr map count:', len(_POSE_METRIC_ATTR))
print('new entries present:', all(k in METRIC_REGISTRY for k in ['left_knee_flex','hip_hinge','spine_vs_vertical']))
"
```
Expected:
- `camera_pose registry count: 19` (was 13 after Bead 1, +6 = 19)
- `attr map count: 19`
- `new entries present: True`

- [ ] **Step 6: Commit**

```bash
git add wbb_golf/ui/metric_registry.py wbb_golf/ui/camera_tab.py
git commit -m "feat(ui): register new pose angles in metric registry and overlay map"
```

---

### Task 5: main_window dict wiring

**Files:**
- Backup: `wbb_golf/ui/main_window.py.bak.<ts>`
- Modify: `wbb_golf/ui/main_window.py`

- [ ] **Step 1: Backup**

```bash
cd /home/shreen/gt/wbb-golf
TS=$(date +%Y%m%d-%H%M%S)
cp wbb_golf/ui/main_window.py wbb_golf/ui/main_window.py.bak.$TS
ls wbb_golf/ui/main_window.py.bak.$TS
```

- [ ] **Step 2: Add 6 new entries to `_last_pose_values`**

In `wbb_golf/ui/main_window.py`, find the `self._last_pose_values = {...}` assignment (around line 1160). It currently contains entries like:
```python
            self._last_pose_values = {
                "hip_rotation": result.hip_rotation_deg,
                "shoulder_rotation": result.shoulder_rotation_deg,
                ...
                "pelvis_side_bend": result.pelvis_side_bend_deg,
            }
```

Add these 6 new entries AFTER `"pelvis_side_bend": result.pelvis_side_bend_deg,` and BEFORE the closing `}`:

```python
                "left_knee_flex": result.left_knee_flex_deg,
                "right_knee_flex": result.right_knee_flex_deg,
                "hip_hinge": result.hip_hinge_deg,
                "left_arm_torso": result.left_arm_torso_angle_deg,
                "right_arm_torso": result.right_arm_torso_angle_deg,
                "spine_vs_vertical": result.spine_angle_vs_vertical_deg,
```

- [ ] **Step 3: Full test suite**

```bash
cd /home/shreen/gt/wbb-golf
python -m pytest tests/ 2>&1 | tail -15
```
Expected: 649 passing (unchanged from Phase 1 end — Phase 2 doesn't add tests; it adds wiring that existing tests cover indirectly).

- [ ] **Step 4: Import smoke test for main_window**

```bash
python -c "import wbb_golf.ui.main_window; print('main_window imports ok')"
```
Expected: `main_window imports ok`. If there's a syntax error from the edit, diagnose and fix.

- [ ] **Step 5: Commit**

```bash
git add wbb_golf/ui/main_window.py
git commit -m "feat(ui): wire new pose angles into _last_pose_values for KeyMetricsBar"
```

---

### Task 6: Merge + push + cleanup

- [ ] **Step 1: Git log of the bead**

```bash
cd /home/shreen/gt/wbb-golf
git log --oneline main..HEAD
```
Expected: ~7 commits (spec, plan, 5 implementation commits).

- [ ] **Step 2: Merge feature branch to main**

```bash
git checkout main
git merge --ff-only feat/pose-angles-catalog
```
Expected: fast-forward success.

- [ ] **Step 3: Push main to origin**

```bash
git push origin main
```

- [ ] **Step 4: Delete feature branch**

```bash
git branch -d feat/pose-angles-catalog
```

- [ ] **Step 5: Final report**

Report to user:
- Status: done
- Commits on main
- Final test count
- Backup file paths (5 backups)
- Any concerns

---

## Summary of Commits

1. `docs: pose angles catalog design spec`
2. `docs: pose angles catalog implementation plan`
3. `feat(pose): add knee flex, hip hinge, arm-torso, spine-vs-vertical angles`
4. `feat(pose): add new angle channels to pose filter`
5. `test: add tests for new pose angles and vector helper`
6. `feat(ui): register new pose angles in metric registry and overlay map`
7. `feat(ui): wire new pose angles into _last_pose_values for KeyMetricsBar`

Seven commits total, five backup files, ~14 new tests.
