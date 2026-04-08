# Pose Angle Catalog — Design (Bead 1.5)

**Date:** 2026-04-08
**Status:** Approved (self-approved — user AFK, blanket permission granted)
**Target version:** v0.5.42
**Depends on:** Bead 1 (configurable pose overlay) merged to main at `8573eec`

## Goal

Add 6 new pose angles to `GolfPoseResult` that are useful for golf coaching but not currently computed: lead/trail knee flex, hip hinge, lead/trail arm-torso angle, and a corrected spine-vs-vertical angle. All new angles flow through the existing filter → registry → overlay pipeline.

## Non-goals

- Do NOT modify the legacy `spine_angle_deg` formula. It is consumed by `coach/rules/early_extension.py` and `coach/rules/loss_of_posture.py`, which are tuned to its current output. The new `spine_angle_vs_vertical_deg` is a parallel field; migrating rules to it is a future concern.
- Do NOT add phase-aware snapshotting (Bead 2).
- Do NOT add benchmarks or coach panel comparisons (Bead 3).
- Do NOT add handedness awareness. New L/R fields are computed for both sides; the consumer (coach panel, overlay, future rules) decides which is "lead" vs "trail" based on handedness. For Bead 1.5 there is no handedness setting.

## New fields on `GolfPoseResult`

All 6 fields are `float | None = None`. None is returned when any required landmark is missing, matching the existing limb-angle convention.

| Field | Math | Convention |
|---|---|---|
| `left_knee_flex_deg` | `_three_point_angle(L_hip, L_knee, L_ankle)` | 180° = straight; lower = more flex |
| `right_knee_flex_deg` | `_three_point_angle(R_hip, R_knee, R_ankle)` | same |
| `hip_hinge_deg` | Angle between torso vector `(mid_hip → mid_shoulder)` and mean thigh vector `(mid_hip → mid_knee)` | 180° = standing straight; 90° = fully folded forward |
| `left_arm_torso_angle_deg` | Angle between torso vector and L upper-arm vector `(L_shoulder → L_elbow)` | 0° = arm against side; 90° = arm perpendicular to spine |
| `right_arm_torso_angle_deg` | Same for right side | same |
| `spine_angle_vs_vertical_deg` | Angle between torso vector and world vertical `(0, -1, 0)` in MediaPipe world coords | 0° = perfectly upright; unsigned magnitude of total tilt |

All new angles use `acos(clamp(dot / (|a||b|), -1, 1))` returning values in [0°, 180°]. No direction/sign information — that's already captured by the existing `torso_forward_bend_deg` / `torso_side_bend_deg` / `pelvis_*` fields.

## MediaPipe landmark constants to add

```python
LEFT_KNEE = 25
RIGHT_KNEE = 26
LEFT_ANKLE = 27
RIGHT_ANKLE = 28
```

These are already used elsewhere in the codebase (e.g., `camera_tab.py::_CONNECTIONS`) via literal integers. Adding them as named constants in `pose_processor.py` matches the existing pattern for hips/shoulders/elbows/wrists.

## New helper: `_angle_between_vectors`

```python
def _angle_between_vectors(v1, v2) -> float | None:
    """Angle in degrees between two 3-tuples (v1, v2), or None on degeneracy."""
    dot = v1[0]*v2[0] + v1[1]*v2[1] + v1[2]*v2[2]
    mag1 = math.sqrt(v1[0]**2 + v1[1]**2 + v1[2]**2)
    mag2 = math.sqrt(v2[0]**2 + v2[1]**2 + v2[2]**2)
    if mag1 == 0.0 or mag2 == 0.0:
        return None
    cos_a = max(-1.0, min(1.0, dot / (mag1 * mag2)))
    return math.degrees(math.acos(cos_a))
```

Lives in `pose_processor.py` next to `_three_point_angle()`. Used for hip hinge, arm-torso, and spine-vs-vertical. Knee flex continues to use `_three_point_angle()`.

## Filter channel classification

New channels added to existing frozensets in `wbb_golf/processing/pose_filter.py`:

**`TRUNK_CHANNELS`** (slow bandwidth):
- `hip_hinge_deg`
- `spine_angle_vs_vertical_deg`

**`LIMB_CHANNELS`** (fast bandwidth):
- `left_knee_flex_deg`
- `right_knee_flex_deg`
- `left_arm_torso_angle_deg`
- `right_arm_torso_angle_deg`

Trunk vs limb classification is about motion bandwidth. Hip hinge and spine-vs-vertical are posture metrics that change slowly through the swing. Knee flex and arm angles change fast through transition and impact — limb bandwidth.

## Metric registry entries

Six new `MetricDef` entries in the Camera/Pose section of `metric_registry.py`, matching the pattern of the existing elbow/wrist entries:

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

Registry key → attribute map additions in `camera_tab.py::_POSE_METRIC_ATTR`:

```python
"left_knee_flex": "left_knee_flex_deg",
"right_knee_flex": "right_knee_flex_deg",
"hip_hinge": "hip_hinge_deg",
"left_arm_torso": "left_arm_torso_angle_deg",
"right_arm_torso": "right_arm_torso_angle_deg",
"spine_vs_vertical": "spine_angle_vs_vertical_deg",
```

Bead 1's test `test_pose_metric_attr_map_covers_all_camera_pose_registry_keys` will FAIL until the map is updated — that's the forcing function to keep the map in sync.

## main_window dict wiring

The `_last_pose_values` dict in `main_window.py` (around line 1160) needs 6 new entries so the new angles flow into `KeyMetricsBar`, dashboard tiles, and the OBS draggable overlay:

```python
"left_knee_flex": result.left_knee_flex_deg,
"right_knee_flex": result.right_knee_flex_deg,
"hip_hinge": result.hip_hinge_deg,
"left_arm_torso": result.left_arm_torso_angle_deg,
"right_arm_torso": result.right_arm_torso_angle_deg,
"spine_vs_vertical": result.spine_angle_vs_vertical_deg,
```

## Testing

Extend `tests/test_pose_processor.py`:

**Helper update:** Extend `_make_landmarks()` to accept optional `lkn, rkn, lan, ran, lel, rel` kwargs so tests can populate knee/ankle/elbow landmarks. Existing tests pass unchanged (new kwargs default to `(0,0,0)`).

**New test class `TestNewAngles`:**

- `test_knee_flex_straight_leg_is_180` — hip/knee/ankle colinear vertical → 180°
- `test_knee_flex_90_degrees` — knee at right angle → ~90°
- `test_knee_flex_none_when_landmark_missing` — missing ankle → None
- `test_hip_hinge_standing_straight_is_180` — mid_hip → mid_shoulder upward, mid_hip → mid_knee downward → 180°
- `test_hip_hinge_folded_90_degrees` — torso horizontal, thighs vertical → ~90°
- `test_left_arm_torso_arm_down_beside_body_is_0` — shoulder above hip, elbow below shoulder → ~0°
- `test_left_arm_torso_arm_horizontal_is_90` — elbow out to the side at shoulder height → ~90°
- `test_right_arm_torso_mirror_of_left` — symmetric test
- `test_spine_vs_vertical_upright_is_0` — torso vector purely along -Y → 0°
- `test_spine_vs_vertical_45_degree_lean_is_45` — torso vector at 45° to -Y → 45°
- `test_spine_vs_vertical_never_none_when_landmarks_present` — basic completeness check
- `test_all_new_fields_are_none_when_optional_landmarks_missing` — only shoulders+hips provided → knee/arm/hinge are None but spine_vs_vertical is populated

Target: ~12 new tests. All existing 635 tests still pass.

## Phasing

Per CLAUDE.md's max-5-files-per-phase rule, split into two phases:

**Phase 1 — Compute + filter + tests (3 files):**
- `wbb_golf/camera/pose_processor.py` — add landmark constants, `_angle_between_vectors`, 6 new fields on `GolfPoseResult`, 6 computations in `update()`, add to `_apply_filter` dict
- `wbb_golf/processing/pose_filter.py` — extend `TRUNK_CHANNELS` and `LIMB_CHANNELS`
- `tests/test_pose_processor.py` — add `TestNewAngles` class with ~12 tests

Ships value: math is correct, tests green. Overlay doesn't show the new angles yet because registry + map aren't updated — that's Phase 2.

**Phase 2 — UI plumbing (3 files):**
- `wbb_golf/ui/metric_registry.py` — add 6 `MetricDef` entries
- `wbb_golf/ui/camera_tab.py` — add 6 entries to `_POSE_METRIC_ATTR`
- `wbb_golf/ui/main_window.py` — add 6 entries to `_last_pose_values` dict

Ships value: new angles visible in `KeyMetricsBar`, dashboard tiles, OBS overlay, and can be added to the video overlay via `overlay_pose_metrics` setting.

## Backups

Before Phase 1:
- `wbb_golf/camera/pose_processor.py.bak.<ts>`
- `wbb_golf/processing/pose_filter.py.bak.<ts>`

Before Phase 2:
- `wbb_golf/ui/metric_registry.py.bak.<ts>`
- `wbb_golf/ui/camera_tab.py.bak.<ts>`
- `wbb_golf/ui/main_window.py.bak.<ts>`

Test file (`tests/test_pose_processor.py`) is backed up as normal since it's being modified.

## Risks

1. **Hip hinge math at follow-through.** When one leg is lifted or the pelvis has rotated significantly, mean-thigh-vector math gets weird. Mitigation: document that hip hinge is most reliable at address and top. Bead 2 (phase snapshots) will naturally limit hip hinge reads to phases where stance is stable. Bead 1.5 ships the raw live value; users see transient spikes during follow-through and that's acceptable.

2. **Arm-torso angle sign ambiguity.** `acos` returns unsigned [0°, 180°]. An arm raised to the right vs left of the torso looks the same. For a golf swing, the arm is mostly in front or beside the torso so this is rarely a problem, but it's worth noting. Direction/sign information is not part of this bead.

3. **`spine_angle_vs_vertical_deg` field name conflict confusion.** Users will see BOTH `spine_angle` (legacy, in registry as key `spine_angle`) AND `spine_vs_vertical` (new) in the overlay key list. The label difference ("Spine Angle" vs "Spine v. Vertical") needs to be clear enough. Mitigation: labels chosen to be distinct; release notes should explain both exist and the rationale.

4. **Knee flex "straight leg" expectation.** Anatomically, a "straight leg" at address is actually ~170-175° not perfectly 180° because of slight knee flex. Tests use 180° for perfectly colinear points — this is geometric, not anatomical, and correct for unit-testing the math.

5. **Filter channel classification correctness.** If knee flex is mis-classified as trunk-bandwidth, it will smooth too aggressively and miss the transition spike. Decision documented above: knee flex and arm angles are LIMB, hip hinge and spine-vs-vertical are TRUNK.

## Out of scope (follow-up beads)

- **Bead 2:** phase-aware snapshots of all pose angles
- **Bead 3:** benchmark values + coach panel comparison
- **Future:** migrate `early_extension.py` and `loss_of_posture.py` coach rules to use `spine_angle_vs_vertical_deg` instead of the legacy `spine_angle_deg`, once we've validated the new formula matches coach expectations
- **Future:** handedness setting + "lead/trail" label on UI
- **Future:** signed arm-torso angles if users request direction information
