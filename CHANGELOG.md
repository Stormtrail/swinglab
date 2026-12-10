# Changelog

## Unreleased

- Require fresh unloaded observations after dual-board assignment; automatic
  and manual physical tare reject loaded, duplicate and invalid readings.
- Retain native individual board corner loads and available ADC counts,
  plus pre-software-tare grouped values and per-board timestamps; export
  cumulative dual-Wii acquisition/pairing diagnostics at capture start/end.
- Reject serial measurements without explicit valid calibration instead of
  silently treating raw counts as kg.
- Break visual histories on invalid readings and clear stale spatial maps;
  preserve actual sample time during video review.

- Introduce SwingLab 1.2 branding: original concept/software by Shanktuary,
  continued development by Stormtrail. Retain upstream version and Git build ID.
- Add fixed-scale interpolated heat maps, configurable visualization slots,
  foot load, quadrant and total-load alternatives, an optional Studio palette
  and preset, and a synchronized simulated preview gallery.
- Include force-only recordings in the library, mark personal references,
  compare pressure/CoP recordings with elapsed time or manual checkpoint
  alignment and optional descriptive ranges. Save manual review annotations
  in independent sidecars and display timestamped camera snapshots if available.
  No prescribed targets, grades, audible feedback or automated coaching added.

- Preserve the current board on failed candidate connection and release both
  unused dual-board candidates, including partial-open failures. Label live,
  unavailable, stale and replay force data separately from capture messages;
  retain historical values rather than silently presenting them as current.
  Add keyboard focus cues and local Git revision in Settings About.

- Improve compact and high-DPI layouts: wrap toolbar and capture controls,
  scroll metric tiles and long dialog bodies, preserve dashboard layout while
  tabbing compact panels, and make plot labels and semantic text readable in
  all themes. Correct the heat-map image-to-board coordinate mapping.

- Expose offline Trackman CSV association in Swing Replay with explicit column
  mapping, event/tolerance/clock controls, candidate inspection, protected
  report export, and replay of uniquely matched recordings.

- Correct rolling CoP path length and RMS sway with incremental statistics,
  a timestamped 15-second application window and gap-aware path segments.
  Use running moving averages and avoid repeated frame timestamp allocations.

- Share capture initialization/finalization and calibration resets across
  manual/automatic capture and board selection. Publish completed sidecars
  after companion files close; auto-replay waits for them, with a stable-file
  fallback for legacy captures.

- Analyze every acquired and replayed valid reading in acquisition order;
  record each compression/impact result on its own sample and render once
  per UI tick. Break velocity and pending standing windows on invalid data;
  calibrate timestamped standing loads after one actual second.

- Pair fresh dual-board readings once within a provisional host-time skew
  tolerance; preserve individual board/device timing and sensor precision in
  CSV. Reject missing/invalid Wii HID factory calibration and remove unsupported
  temperature compensation from the eight-byte sensor report.

- Add an offline Trackman shot association utility for normalized, timezone-aware
  CSV imports. Match unique shot/impact pairs by UTC with configurable tolerance
  and known clock offset; flag ambiguous and unmatched shots in a separate report.

- Save recording synchronization sidecars with UTC/monotonic clock anchors,
  sample coverage, estimated pressure impacts, timestamped trigger receipts,
  launch-monitor receipt IDs, and per-video capture timestamps. Prevent
  same-second recordings from overwriting previous captures. Synchronize
  force/video review by capture time; drain due replay samples and keep a
  time-based CoP pre-roll window at higher acquisition rates.

- Generate synthetic readings on a deterministic 100 Hz time grid, independent
  of polling cadence. Retain the original 80 kg constant-load baseline and add
  configurable bodyweight, mirrored handedness, and illustrative dynamic
  driver, iron, chip, and putt profiles for repeatable testing.

- Establish physical bodyweight from a stable window of address-phase loads;
  clear incomplete windows on invalid readings and reset on golfer/connection
  changes. Use the simulator's known reference load. Keep the per-sensor drift
  floor and minimum total-load threshold independent of bodyweight.

- Preserve invalid, low-load, and tare readings in live CSV and pre-roll with
  original timestamps, sensor readings, and explicit validity/reason columns.
  Replay retains their time slots without feeding invalid CoP to swing analysis.

- Use Qt's precise acquisition timer at the existing 16 ms interval.
- Save completed swing compression results in live CSV recordings and in the
  pre-roll buffer while preserving all valid samples in acquisition order.

- Made Settings scroll when vertical space is limited so controls remain
  readable and reachable. The main toolbar now labels the Settings button.
- Show the simulator's physical-board-only Tare message over Settings.

- Fixed simulator startup and manual tare so the generated golfer load reaches
  CoP processing intact. Switching to the simulator discards unfinished tare
  samples from a physical board. Physical boards retain automatic and manual tare.
