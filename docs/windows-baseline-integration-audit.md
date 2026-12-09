# Windows baseline integration and code audit

Date: December 9, 2026

Branch: `dev/windows-baseline` (local). Original recovery baseline: `3174e1ae`.

## Completed development milestones

| Milestone | Local commit | Changes |
| --- | --- | --- |
| SL-001 | `ff8627a` | Simulator tare bypass |
| SL-002 | `50a36c1` | Precise 16 ms Qt timer |
| SL-003 | `d3a04d6` | Record completed compression results |
| SL-004 | `bed2344` | Retain invalid samples and timeline |
| SL-005 | `f6eeca9` | Stable bodyweight reference and independent sensor drift threshold |
| SL-006 | `4dbd62a` | Deterministic 100 Hz synthetic acquisition and configurable profiles |
| SL-007 | `339e7c1` | UTC and monotonic metadata, trigger and video timing, replay alignment |
| SL-008 | `e7a4667` | Offline shot association framework |

The two Settings usability commits and the visible Tare feedback commit are
also retained in branch history.

## Validation

The cumulative automated suite ran with the project's Python 3.11 virtual
environment and Qt offscreen. It passed **755 tests, zero failures, zero
skips**. The six previously skipped widget tests now execute. The approved
test run had access to the Windows certificate store required by the
existing updater test. A separate 150% Qt scaling run passed all five
Settings sizing and simulator Tare dialog tests.

The integration tests exercise real MainWindow widgets and recording studio
handlers, isolated settings and profiles, a deterministic simulator and a
scripted single-board substitute, CSV/metadata serialization, video review
using actual locally generated MP4 files, and normalized offline shot matching.
External integrations are disabled during these tests. The synthetic
two-camera case covers an invalid CoP row and different frame timestamps.

Reproduce the automated suite:

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider
```

### Real-time measurement

Separate live Qt event-loop runs exercised the actual Settings and Tare
button, recording studio, physical-independent simulated acquisition, CSV and
metadata output, and force-only replay. The two captures used temporary files.

| Metric | 80 kg baseline | 100 kg driver |
| --- | ---: | ---: |
| Capture wall time | 6.086 s | 10.015 s |
| UI ticks | 372 | 607 |
| UI ticks/s | 61.13 | 60.61 |
| Median UI tick gap | 16.52 ms | 16.82 ms |
| CSV samples | 609 | 1,003 |
| Valid CSV samples | 609 | 1,003 |
| Recorded sample cadence | 100.000 Hz | 100.000 Hz |
| Min/max recorded sample gap | 10.000/10.000 ms | 10.000/10.000 ms |
| Minimum/maximum total load | 80/80 kg | 80/165 kg |
| Completed compression ratios | 1.000, 1.000 | 1.552, 1.533 |
| Inferred pressure-phase impact events | 2 | 2 |
| Replay wall time | 5.998 s | 10.061 s |

All readings in both runs were valid; no unexpected missing or reversed
timestamps were observed. The driver run associated both synthetic imported
shots to unique pressure events (zero ambiguous or unmatched). The pressure
events are phase estimates, and the driver curve is a test fixture, not a
measured golf swing. Repeated filtered compression ratios differed slightly
despite identical underlying load curves; see recommendation 3.

The single-board substitute verified 50-sample auto and manual tare,
interrupted standing calibration, eventual 100 kg reference, preservation of
invalid and tare CSV rows, and the fixed 0.3 kg drift gate. The GUI integration
opened Settings and confirmed the visible simulator-only Tare message.

## Prioritized findings and suggested work

These findings were reviewed against local source. A reproduced issue has
an isolated executable observation; a source finding needs targeted testing
before a change is finalized.

| Priority | Finding | Evidence and next change |
| --- | --- | --- |
| P0 | Dual-board acquisition repeats stale measurements | Reproduced: one input reading per board followed by empty reads produced ten combined readings. [DualWbbBackend.read](../wbb_golf/board/dual_wbb_backend.py) caches both plates and assigns a new host timestamp on every call. Emit only new measurements, keep both original plate timestamps, enforce pairing/skew rules, and distinguish missing or stale data. Add asynchronous two-board regression cases before physical validation. |
| P0 | Wii HID calibration and temperature handling need verification | [HidBackend.read](../wbb_golf/board/hid_backend.py) falls back to ADC values when factory calibration is absent, but downstream code treats them as kg. The same function unpacks the eight extension bytes as four sensor values and also treats byte 7 as temperature. That byte is part of the fourth sensor word in the current parse. Verify the report format and calibration provenance; reject or flag uncalibrated data and establish measured noise/drift with unloaded and known-load tests. |
| P1 | Analysis cadence differs from recording cadence | The simulator recorded 100 Hz while swing phase, velocity, bodyweight and compression advanced at approximately 61 Hz. [MainWindow._tick](../wbb_golf/ui/main_window.py) updates torque for every valid sample but advances those other processors on the final valid sample of a batch. Introduce one per-acquired-sample analysis pipeline, then render the latest snapshot at an independent UI cadence. Keep filters and time windows based on timestamps. |
| P1 | Auto-replay can announce an incomplete recording | Reproduced: the [ReplayFolderObserver](../wbb_golf/recording/folder_observer.py) emitted a CSV while its writer was active and emitted no new event on completion. MainWindow ignores events while recording, so the completion event may be lost; an external incomplete file can also be loaded. Publish a finalized-recording signal or atomic completion marker, wait for sidecar completion, and retain a deliberate legacy fallback. |
| P1 | Raw precision and provenance vary | [SwingRecorder.write](../wbb_golf/recording/recorder.py) rounds valid sensor values to whole kg but preserves the invalid sensor values with full precision. Preserve sensor precision uniformly, record units, calibration ID, board geometry, backend and device timestamps. Keep derived values reproducible from the recorded inputs. |
| P1 | Calibration resets and normalization have multiple owners | [MainWindow](../wbb_golf/ui/main_window.py) has separate single- and dual-board setup paths; switching physical connections during a pending tare may keep samples from the previous connection. Compression establishes another address baseline and bodyweight normalization has its own stable window. Consolidate acquisition reset, explicit valid reference, status and calibration metadata; verify both physical boards independently. |
| P1 | Replay quality and timing need explicit limits | Invalid rows are retained and skipped by the processing pipeline, but the dashboard can retain its previous valid display during a gap. Show an unavailable-data state. Record measured host clock offset against an authorized launch-monitor export, and distinguish actual detector timing from pressure estimates and receipts. |
| P1 | Rolling CoP path length is cumulative | Reproduced: a three-sample window updated at positions 0 through 9 mm reported 9 mm of path length; the last three positions span 2 mm. [CoPStabilityMetric](../wbb_golf/processing/cop.py) removes old coordinates but does not subtract their segment length. Define window versus session semantics, reset across golfer/backend changes, and maintain rolling statistics incrementally. |
| P2 | MainWindow owns too many lifecycle responsibilities | The near-2,000-line [MainWindow](../wbb_golf/ui/main_window.py) combines backend connections, timer acquisition, processing, recording lifecycle, review, camera and launch-monitor integrations. Extract a testable acquisition processor and recording coordinator, then unify manual and auto-capture start/stop and their companion files. Preserve established entry points. |
| P2 | Review searches repeatedly allocate timestamp arrays | [FrameBuffer.get_frame_by_timestamp](../wbb_golf/camera/frame_buffer.py) and [ReviewController._find_nearest](../wbb_golf/ui/review_controller.py) rebuild lists on each lookup. Cache timestamp indexes as buffers update; use binary search directly on time-sorted samples and keep bounded time-based frame/force pre-roll. Profile camera copies and memory use before optimizing. |
| P2 | Measurement names and interpretation need validation | [TorqueCalculator](../wbb_golf/processing/torque.py) derives a diagonal-load estimate from vertical sensor values; it should be presented as an estimate until physically validated. Compression measures filtered vertical loading relative to an address baseline; make the normalization and detection method explicit in exported metrics. |
| P2 | Build identity and testability | Expose the local build/commit identity in About alongside the upstream version. Maintain the integration suite and exercise the settings dialogs at multiple DPI scales and native Windows display. A real Trackman adapter can be added after an authorized export confirms its schema and clock domain. |

## Proposed sequence

1. Resolve duplicate dual-board reads and establish trustworthy sensor
   timestamps and units. Validate static loads, zero drift and inter-board skew
   before interpreting swing measurements.
2. Separate acquisition-rate processing from render-rate updates. Benchmark
   sample counts, peak forces, compression and CPU usage at steady and bursty
   rates.
3. Consolidate recording completion and calibration lifecycle. Add reproducible
   capture/replay tests with interrupted recording, reconnect, partial files
   and invalid samples.
4. Consolidate timestamp alignment and rolling metrics, then measure
   memory/CPU improvements with long recordings and two cameras.
5. Obtain authorized Trackman exports; implement and verify a format-specific
   adapter and time-offset strategy. Add native UI shot association after
   the offline matching behavior is established.

## Remaining validation

The actual Wii Balance Boards, live cameras, audio hardware, live Nova device,
and actual Trackman/iO export have not been exercised in this integration pass.
The 30 kg standing minimum, 5% stable-window criterion and 0.3 kg drift gate
are provisional software criteria requiring physical measurements. The
synthetic profiles validate deterministic software behavior rather than
biomechanical accuracy. UTC anchors are host-wall-clock references; their
sampling uncertainty does not establish cross-device synchronization accuracy.


## Follow-up validation — SL-009 through SL-013

Completed December 9, 2026, on the local Windows baseline branch.

| Milestone | Commit | Full suite |
| --- | --- | ---: |
| SL-009 — Fresh dual-board pairing, HID factory calibration and sensor provenance | `a852a8f` | 762 passed |
| SL-010 — Per-acquired-sample analysis and elapsed-time standing calibration | `693fdfa` | 766 passed |
| SL-011 — Capture finalization and independent calibration lifecycle | `46652c1` | 769 passed |
| SL-012 — Rolling metrics and lookup efficiency | `a928b12` | 772 passed |
| SL-013 — Native offline shot association dialog | `1670e45` | 774 passed |

All five full suites passed with zero failures and zero skips. The SL-010
integration test compared two identical 100 Hz input streams delivered in
different polling batches and at different monotonic clock origins. Force,
compression, torque and impact times agreed.

A final live Qt offscreen test at 150% scaling used the 100 kg driver
synthetic profile. The association dialog buttons had sufficient text
height, the recorder completed normally, and the capture context identified
the configured 100 kg reference.

| Final live smoke | Result |
| --- | ---: |
| Wall time | 8.558 s |
| UI updates | 485 (56.67/s) |
| CSV readings | 858, all valid |
| Recording cadence | 100 Hz, 10.000 ms minimum and maximum gaps |
| Total load | 80–165 kg |
| Completed ratios | 1.588, 1.588 |
| Estimated pressure impacts | 2 |

The SL-012 microbenchmark compared source from the SL-011 commit to the new
implementation on this laptop. These are isolated computation measurements,
not end-to-end application speedups.

| Workload | Before | After |
| --- | ---: | ---: |
| 20,000 rolling metric updates with RMS reads, 1,500 sample window (median of 3 runs) | 5.041 s | 0.02145 s |
| 20,000 nearest-frame queries against 900 buffered frames | 0.3171 s | 0.0151 s |

Final RMS values matched to floating-point precision. The path length now
reflects retained segments rather than lifetime accumulation and breaks at
invalid readings or discontinuities.

### Still requiring physical hardware or an authorized source export

- Confirm both Wii Balance Boards connect and return valid, increasing
  factory calibration points. Verify zero, known static loads, orientation,
  drift, and reproducibility. The current HID parsing no longer assumes
  temperature is encoded in a sensor byte; actual temperature effects remain
  unmeasured.
- Measure actual individual board sample rates, host receipt skew, delayed or
  lost readings, and pairing losses. The 50 ms host-timestamp matching
  tolerance is provisional. A paired host receipt time does not demonstrate
  hardware-level simultaneous acquisition. Verify independent board timestamps
  in recorded CSVs; keep the ESP32 clock domain distinct where applicable.
- For DIY serial force plates, confirm actual scale factors and calibration
  provenance. The existing identity-calibration fallback is not a verified
  conversion from ADC counts to kilograms.
- Verify stable bodyweight and sensor noise criteria on the real boards.
  Filter coefficients and torque/compression interpretation still require
  physical validation across actual acquisition rates.
- Exercise real camera and audio hardware and measure capture, detection, and
  launch-monitor receipt latency.
- Obtain an authorized representative Trackman/iO export containing actual
  shot identifiers, timestamps with timezone/clock meaning, and desired
  ball/club fields. Confirm format, units, time semantics, and clock offset
  before implementing a format-specific adapter. The native dialog and CLI
  support the explicitly mapped, timezone-aware normalized CSV format now.
  Neither actual Trackman connectivity nor proprietary export compatibility
  has been established.

The SL-013 dialog is available from Swing Replay > Associate Trackman CSV.
It displays matched, ambiguous and unmatched shots, lists candidate events,
exports a new JSON report, and opens uniquely matched recordings.
See [offline shot association](trackman-offline-association.md).
