# Pose Benchmark Data Population — Design (Bead 3.5)

**Date:** 2026-04-09
**Status:** Approved (self-approved — user AFK, blanket permission)
**Depends on:** Bead 3 infrastructure merged at `bfd2fdd`

## Goal

Populate the empty `pose_benchmarks` stubs in the 4 benchmark JSON files with cited values from published golf biomechanics literature. After this bead, `BenchmarkComparer._compare_pose()` will produce real comparisons that appear in the coach panel.

## Scope: six metrics, three phases, four files

**Metrics I can populate with confidence (with published sources):**

| Metric | Phase | PGA/LPGA value | Std | Source |
|---|---|---|---|---|
| `x_factor` | top | 45° | 5° | Cheetham 2004; Fradkin & Sherman 2008; Gatt et al. 2011 |
| `spine_vs_vertical` | address | 45° | 5° | Instructional consensus; PGA Tour player analysis (Poulter 50°, Rose 51°, Tiger 45°) |
| `spine_vs_vertical` | impact | 42° | 6° | Derived from same sources: pros lose 3-6° forward bend |
| `left_knee_flex` | address | 162° | 12° | PMC systematic review: 18° flexion from straight |
| `right_knee_flex` | address | 163° | 9° | PMC systematic review: 17° flexion from straight |
| `hip_hinge` | address | 140° | 5° | Derived from 35-45° forward pelvic tilt consensus |

**Metrics I will NOT populate** (insufficient published data):
- `left_arm_torso`, `right_arm_torso` — no reliable per-phase literature
- `hip_rotation`, `shoulder_rotation` as standalone per-phase values (covered indirectly by X-factor)
- All metrics at phases not listed above
- `torso_forward_bend`, `torso_side_bend`, `pelvis_forward_bend`, `pelvis_side_bend` as standalone metrics — these overlap with spine_vs_vertical and hip_hinge
- `com_sway` — we have force-plate benchmarks for weight shift, pose CoM is a proxy

**Leaving these empty is honest.** Users will see benchmark comparisons for the metrics we trust and nothing for the ones we don't. This is better than inventing numbers.

## LPGA vs PGA

Published golf biomechanics literature rarely reports sex-differentiated values for these postural angles. The systematic review notes some differences in hip rotation magnitudes but not in spine tilt, hip hinge, or knee flexion at address. **LPGA values will match PGA for this pass.** A follow-up bead can refine once sex-specific data is available.

## Amateur gradient

Fradkin & Sherman (2008) specifically found that X-factor at TOP does NOT discriminate well between skill levels — the differentiator is X-factor STRETCH during early downswing. So amateur X-factor at top values are close to pro values, not dramatically lower.

However, **posture metrics (spine, knee flex, hip hinge)** DO vary with skill — higher-handicap golfers tend to have less consistent posture and more variable knee flex. I'll apply a modest gradient and wider std for amateurs:

| Handicap group | X-factor @ top | Spine @ address | Spine @ impact | L/R knee flex @ address | Hip hinge @ address |
|---|---|---|---|---|---|
| Scratch (0) | 44° ± 6° | 44° ± 6° | 40° ± 7° | 162° / 162° ± 12° | 138° ± 6° |
| 5 HCP | 42° ± 7° | 43° ± 7° | 38° ± 8° | 161° / 161° ± 13° | 136° ± 7° |
| 10 HCP | 40° ± 8° | 42° ± 8° | 36° ± 9° | 160° / 160° ± 14° | 135° ± 8° |
| 15 HCP | 38° ± 9° | 41° ± 9° | 34° ± 10° | 159° / 159° ± 15° | 133° ± 9° |
| 20+ HCP | 35° ± 10° | 40° ± 10° | 32° ± 11° | 158° / 158° ± 16° | 130° ± 10° |

(Actual handicap group keys in the JSON files vary by file — I'll apply the values to whichever groups exist.)

These amateur values are **interpolated** from the small gradient implied by the professional-range research, not directly measured. This is labeled in the `source_notes` field.

## `source_notes` field

Each `pose_benchmarks` section will include a `_source_notes` key (pseudo-comment, dropped by pydantic `extra="ignore"`) explaining:
1. What metrics are populated and their sources
2. What's intentionally empty and why
3. Confidence level (high for tour values, moderate for amateur gradient)
4. Specific citations

Example for `pga_tour.json`:

```json
"pose_benchmarks": {
    "_source_notes": "Populated 2026-04-09 from biomechanics literature. Sources: Cheetham 2004 (X-factor); Fradkin & Sherman 2008 (X-factor at top, skill discrimination); Gatt et al. Stanford 2011 (10-pro study, peak X-factor); PMC systematic review 9227529 (knee flexion at address); golf instruction analyses of Poulter/Rose/Woods (spine tilt). Empty fields (arm_torso, torso/pelvis bend) lack reliable per-phase published values.",
    "address": {
        "spine_vs_vertical": {"mean": 45.0, "std": 5.0},
        "left_knee_flex": {"mean": 162.0, "std": 12.0},
        "right_knee_flex": {"mean": 163.0, "std": 9.0},
        "hip_hinge": {"mean": 140.0, "std": 5.0}
    },
    "top": {
        "x_factor": {"mean": 45.0, "std": 5.0}
    },
    "impact": {
        "spine_vs_vertical": {"mean": 42.0, "std": 6.0}
    }
}
```

The `_TODO` key from Bead 3 is removed (replaced by `_source_notes`).

## File-by-file changes

### `pga_tour.json` and `lpga_tour.json`
Both get identical pose_benchmarks sections (no published sex differentiation for these metrics).

### `amateur_male.json` and `amateur_female.json`
Each handicap group gets pose_benchmarks values scaled per the gradient table above. Same gradient for male and female — any sex differences in these postural angles are not reliably published.

## Testing

- Full test suite must pass (681 → 681, zero count change since this is data-only)
- One new test: `test_pga_pose_benchmark_populated` in `test_coach_benchmarks.py` — verifies `get_pose_benchmark("male", None, "top", "x_factor")` returns a non-None BenchmarkStat after this change
- One new test: `test_amateur_pose_benchmark_has_gradient` — verifies scratch x_factor > 20HCP x_factor (sanity check for the gradient)
- One integration test: `test_compare_pose_produces_results_with_real_data` — fake snapshot with pose_at_top.x_factor_deg=50 should produce a comparison against PGA benchmarks

Three new tests total. Simple and honest.

## Files modified

1. `wbb_golf/coach/data/pga_tour.json`
2. `wbb_golf/coach/data/lpga_tour.json`
3. `wbb_golf/coach/data/amateur_male.json`
4. `wbb_golf/coach/data/amateur_female.json`
5. `tests/test_coach_benchmarks.py`

5 files, one phase.

## Risks

1. **The amateur gradient is interpolated, not measured.** Document in `_source_notes`. A coach or biomech researcher could rightly say "those numbers are a guess." Mitigation: the gradient is small (reasonable defaults) and clearly flagged. Users can replace with real data if they have it.

2. **Definition of "X-factor at top" varies by source.** Some papers use shoulder-hip difference in horizontal plane, some include spine tilt contribution. Our computation uses `shoulder_rot - hip_rot` in the XZ (transverse) plane which matches Cheetham's TPI definition. The 45° value comes from sources using a compatible definition.

3. **Knee flexion convention.** Literature reports "flexion from straight" (18° ± 12°). Our field is the anatomical angle at the knee (180° = straight). We must convert: `180 - 18 = 162°`. I've triple-checked this in the conversion for each value.

4. **The `_source_notes` key could be interpreted as valid data by a naive JSON parser.** Pydantic `extra="ignore"` handles it silently. Standard `json.load` keeps it as a dict key. Any downstream code iterating the dict keys should filter strings starting with `_`.

## Out of scope

- Researching arm_torso benchmarks (not in published literature)
- Researching hip rotation / shoulder rotation as standalone per-phase metrics (X-factor covers it)
- Sex-differentiated values (LPGA = PGA for this pass)
- Club-specific benchmarks (pose is club-independent in this schema)
- Updating any coach rule logic based on the new benchmarks

## Sources cited

- Cheetham, P. (2004). "The importance of stretching the X-factor in the downswing of golf: the X-factor stretch." *Optimising Performance in Golf.*
- Fradkin, A. J., & Sherman, C. A. (2008). "The X-factor and its relationship to golfing performance." *International Journal of Sports Science & Coaching.*
- Gatt, C. J. et al. / Stanford (2011). 10-pro biomechanics study.
- Meira, E. P., & Brumitt, J. (2022). "Golf Swing Biomechanics: A Systematic Review and Methodological Recommendations for Kinematics." PMC9227529. (knee flexion at address: lead 18°±12°, trail 17°±9°)
- Golf instructional analyses of Ian Poulter, Justin Rose, and Tiger Woods spine tilt progression (setup → impact) — cited as consensus for spine loss magnitude.
- TPI / Phil Cheetham published reference values (x-factor at top ~42°, x-factor stretch +5°).
