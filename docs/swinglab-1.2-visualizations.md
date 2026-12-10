# SwingLab 1.2 — observational visualization and review

December 10, 2026. Original concept and software: Shanktuary.
Continued development and enhancements: Stormtrail.

## Product direction

SwingLab is a tool to investigate movements and compare personally meaningful
swings. It does not prescribe pressure targets, score a swing, provide audio
cues or presume the pressure detector knows when the ball was struck. The
original dashboard arrangement and all original graphics remain available.

## Using the new features

- Each of the four force visualization panels has a dropdown. Select any of
  the eight views (including the two heat-map modes). Multiple panels may show
  the same visual; choices persist across normal application shutdown.
- Right-click the dashboard for **Studio visualization preset** (pressure map,
  grouped quadrants, foot load and total load) or **Restore Classic Layout**.
  The latter restores the original default dock arrangement as well as chart
  choices. The toolbar theme selector includes an optional slate Studio theme;
  existing themes remain available.
- Settings → **Visualization Preview** opens a scrollable gallery that applies a
  single deterministic simulated sample to each display, at adjustable speed.
  Pause and restart or choose a synthetic profile. This does not connect to or
  affect the active physical board, recording, calibration or simulator.
- Swing Replay → **Compare recordings** opens an independent inspection view.
  Select a current and reference CSV (a reference can be marked with the checkbox
  and is identified in the library on reopening). Force-only recordings appear
  alongside those with Nova companions.
- Choose left/right, front/back, total load, CoP coordinates or spatial path.
  Elapsed time retains recorded timing; impact alignment requires manually marked
  impacts; phase alignment requires the five chronological manual markers.
  Aligning phases intentionally changes the display time scale and must not be
  used to claim equal tempo. Mark points by selecting current/reference, moving
  the sample slider and choosing a checkpoint. The table shows available L/R
  snapshots. A nearest timestamped video frame is shown for the selected point
  where a matching companion exists; legacy timing is never guessed. Offset is
  available in the image tooltip.
- Optional range compares manually selected recordings. It is a min–max envelope
  wherever every selected recording has valid support, not a model or score.
  Invalid samples or gaps greater than 100 ms are not interpolated across.

## Implementation notes and limitations

- Heat-map distribution uses total-load shares with a fixed color scale.
  Loading uses a fixed 0–50 kg-equivalent corner/group scale, clipped above
  that value. Both are illustrative bilinear interpolation of grouped
  sensors, not measured spatial pressure density or full footprint maps.
- Actual per-board coordinate geometry and reliable lead/trail phase behavior
  require separate work with hardware. Existing physical left/right labels
  remain deliberate; no assumed stance or unvalidated swing coaching is added.
- New review annotations are in `swing_<id>_review.json`; raw CSVs, timing
  metadata, video and Trackman exports remain unchanged. Review controls use
  manual sample indices; do not edit/reorder raw recordings after annotation.
- This is a first pass at a modern UI, not a redesign or a packaged release.
  Native mixed-DPI behavior, camera selection and usefulness of alternative
  graphics need real practice feedback. The initial snapshot is one selected
  camera, not a simultaneous multi-camera contact sheet. The range is
  opt-in, not shown during practice.
- The app still uses the upstream package version for update comparisons;
  About shows product identity, attribution and local commit separately.
  Existing upstream history and notices have not been removed.
- Later candidate work: richer per-phase thumbnail strips, direct marked-
  reference filtering, exportable comparisons, long-duration review
  performance, physical board geometry, and verified real Trackman association.

See [the physical validation workflow](physical-board-trackman-validation.md)
for the hardware and export collection plan.

## Automated validation

- Complete suite: 785 passed, zero skipped.
- Responsive dashboard and settings tests: five passed at each of 100%,
  125%, 150%, 175% and 200% DPI. Dashboard matrix: five logical sizes,
  four themes (100 window/scale/theme combinations).
- Focused tests cover the original widget restoration, new selector during
  recording mode, fixed heat-map scale, one-sample gallery synchronization,
  force-only library and persisted reference/checkpoints, aligned curves,
  and consistency gaps. Physical data and mixed-monitor behavior untested.
