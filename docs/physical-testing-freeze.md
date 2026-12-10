# Physical testing freeze — focused integrity pass

December 10, 2026. This is an addendum to the pinned engineering handoff and
physical-board validation workflow. The feature freeze begins after this
pass; only reproduced defects or hardware readiness corrections are in scope.

## Reproduction and changes

| Concern | Reproduced observation / correction | Commit |
|---|---|---|
| Loaded automatic tare | A 50-reading sequence at 80 kg, fed to the existing blind averaging operation, resulted in 0 kg after subtracting the tare. Assignment previously accepted while the golfer stood on both boards. The assignment now waits for two fresh unloaded observations from both boards; automatic/manual tare must collect 50 distinct, consecutive finite low-load readings. A loaded/invalid reading interrupts the window; duplicate timestamps cannot advance it. | c5fb927 |
| Eight sensor channels | A scripted native pair (10,20,30,40)/(11,21,31,41) became grouped (30,32,70,72); independent corners existed only in last_dual_reading, not the CSV. Native corner values and available ADC words now travel with each accepted pair, through orientation, software tare, pre-roll, valid/invalid CSV and loader. | d031dc8 |
| Uncalibrated serial | Constructing an unconfigured SerialBackend previously gave eight identity coefficients, making ADC units look like kilograms. Opening now requires explicit valid calibration; unconfigured read returns no sample. The custom serial system is intentionally unavailable by default until calibrated. | d031dc8 |
| Pair diagnostics | Prior counters only tracked aggregate left/right drops. Recording sidecar now captures start/end summaries including observed read/fresh/drop counts, timestamp failures, host rate, age, mean/max accepted skew, skew rejection, board open/known HID calibration and observed interruption counts. | d031dc8 |
| Invalid graphs | Classic curves had no invalid data input, connecting valid observations despite intermediate invalid rows; spatial visuals retained stale state. History charts now emit NaN breaks, instantaneous visuals/trails clear, and video review retains capture times and interrupts on unavailable force data. | 5814375 |

The 5 kg unloaded gate is a conservative provisional admission safeguard,
not a revised noise floor, calibration proof or recommended loading. It
requires an explicitly unloaded setup; if tare does not finish, stop and
inspect the data rather than relax the gate based on assumptions. The 0.3 kg
noise floor, 50 ms dual-pair tolerance, and existing swing/compression
thresholds were not tuned. Simulator 80 kg and ~100 kg remain synthetic
software tests only; higher dynamic load fixtures must never be attempted
on consumer boards.

## CSV and diagnostic contract

- The existing raw_tl/raw_tr/raw_bl/raw_br columns remain grouped,
  orientation-adjusted, software-tared inputs to the original CoP pipeline;
  on invalid/tare rows these may still be pre-tare values. Do not treat them
  as eight independent physical sensors or direct ADC counts.
- For each accepted dual pair, left_cells_kg_{tl,tr,bl,br} and
  right_cells_kg_{tl,tr,bl,br} are the eight independently retained native
  board corner kg-equivalent readings, before software orientation or tare.
  The separate left_counts_* and right_counts_* columns are the native HID
  ADC words (available for Wii HID) or native bar ADC counts for calibrated
  serial. source_counts_* are available on raw single-board HID readings.
  This retains native order, not anatomical foot coordinates.
- pre_tare_cells_kg_* retains the grouped four-channel input before software
  tare when tare is applied. Unavailable fields are blank. The original
  left_timestamp/right_timestamp independently retain host receipt timing;
  device_timestamp_us is retained for the serial clock domain when present.
- Diagnostics are in capture_context.board_diagnostics_start/end in
  swing_<id>_metadata.json for dual Wii captures. They are cumulative since
  pairing reset; differences in counters describe the interval. Host rate
  derived from fresh receipt timestamps is not measured device sampling
  rate. Rejected/unmatched individual packets are counted, not stored as
  raw rows; actual Bluetooth packet loss or firmware-level acquisition time
  cannot be inferred reliably. Native ADC values are only available when
  the backend supplies them. Serial beam ADCs and complete calibration
  tables are not persisted by this patch; do not assume complete raw
  hardware preservation beyond the fields described.
- Calibration availability is reported for HID sources; unknown backend
  types are not declared calibrated. Diagnostics count observed open/closed
  transitions; silent disconnects may instead manifest as missing readings
  and stale status. Pair rejection and freshness timestamps must be reviewed
  alongside CSV continuity.
- Invalid samples preserve their acquired timestamps and validity reason.
  Continuous histories break on explicit invalid samples or >100 ms gap
  between displayed observations; this is presentation logic, independent
  of the pairing tolerance. Spatial/instantaneous charts clear on gaps.
  Historical detailed readouts may be retained with the force-state badge.

## Efficient physical test sequence (first session)

Keep both boards on level stable non-slip surfaces; do not intentionally
exceed manufacturer loading conditions. See the full
[physical-board and Trackman workflow](physical-board-trackman-validation.md).
Prioritize this short sequence before any full swing or Trackman session:

1. **Baseline and setup (5 min).** Identify exact application revision in
   About and record board A/B labels, batteries, orientation and spacing.
   Use fresh batteries. Start with each board alone; no cameras, auto-replay,
   audio or Trackman. Keep original CSV and sidecar pairs.
2. **Single board zero/known load (10–15 min per board).** Connect unloaded and
   observe tare wait/completion. Start a recording; unloaded 10 s, stable known
   manageable load at center 10 s, remove 10 s; repeat two or three times.
   Move the same load to controlled front/back/left/right positions; record
   exact positions and masses. Repeat with B.
3. **Dual assignment and tare (5 min).** Label physical sides, follow prompts,
   then step completely off BOTH boards. Verify assignment waits for empty
   observations and tare does not complete while loaded. Record unloaded
   then each board independently using stable manageable known masses. Confirm
   individual channels, orientation, timing and diagnostics in the files.
4. **Controlled transfers (10 min).** Once load and placement are safe, use
   ordinary controlled stance changes without swings; repeat left/right,
   front/back and neutral stance 3–5 times. Stand still between repetitions.
   Check whether different graphics convey the same relative changes.
5. **Record/replay (5 min).** Stop normally, open completed recordings,
   inspect visible gaps, total, left/right distribution, independent
   timestamps and native corners. Keep exact originals. Note any disconnect
   or stale messages and corresponding timestamp.
6. **Progressive movement (only after preceding stages are satisfactory).**
   Begin comfortable slow no-ball rehearsal motions, then normal controlled
   movements within equipment requirements. Do not attempt jumps, stomps,
   stress-load tests or force plates used as unstable platforms. Add camera
   and normal supported Trackman exports only after core readings are trusted.

Capture run name, mass/foot placement, whether expected or anomalous,
app revision, exact file stem, photos of orientation/spacing, original CSV,
metadata, video/shot companions when used and relevant local log excerpts.
Preserve native files unchanged, copy to separate analysis folder. We should
inspect these before deciding whether to change any measurement thresholds.

Feature development remains frozen. Manual segmentation/reference UX,
checkpoint comparison, recording/annotation provenance, incomplete-review
protection, authorized export compatibility, handedness geometry, native
performance and upstream continuous speed recovery remain deferred.

## Regression evidence and freeze revision

- Focused tare and integration: 27 passed.
- Focused board integrity, serial, tare and integration: 46 passed.
- Focused invalid visualization and tare integration: 28 passed.
- Finalized dual metadata test added in b8f31e0; individually passed.
- Final complete suite at application/test revision b8f31e0: **791 passed,
  zero failures, zero skipped**, in 54.09 seconds with QT_QPA_PLATFORM=offscreen.
- No physical boards were connected, and actual Trackman exports were not tested.
