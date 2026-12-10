# SwingLab 1.2 — engineering handoff and independent audit brief

**Prepared:** 2026-12-10 (Pacific time). **Owner:** Stormtrail.
**Original concept and software:** Shanktuary. **Continuing development:** Stormtrail.
**Purpose:** authoritative, point-in-time record of the implemented Windows fork changes since the recovery baseline, separate from the proposed backlog. The parallel audit should independently verify these claims against the pinned source revision; a green test suite is evidence of software contracts, not of golf biomechanics or board accuracy.

## 1. Repository identity and scope

| Field | Value |
|---|---|
| Local checkout | `C:\Users\cys_l\Projects\swinglab` |
| Branch | `dev/windows-baseline` |
| Original baseline | `3174e1ae6b7d04bf940cef33e1f792def4c3ecd3` |
| Audited application HEAD | `2c06dfe56951240f8f53bdf17f23c62d84ecdff2` |
| GitHub fork | [Stormtrail/swinglab](https://github.com/Stormtrail/swinglab/tree/dev/windows-baseline) |
| Publication | Remote branch verified at audited HEAD after the last development push; local remote-tracking ref also matched at handoff inspection |
| Main | Still at `3174e1a` locally, tracking upstream fork `origin/main`; not merged or changed |
| Commit count | 27 development/documentation commits after the baseline |
| Change totals | 75 files; 5,244 additions and 617 deletions; 22 added, 53 modified |
| Working tree before report | No tracked changes; existing untracked `logs/` and `requirements-win-py311.lock.txt` excluded from publication |
| Branding | SwingLab 1.2, a fork/product identifier, **not** upstream semver |
| Upstream version | `VERSION` and actual installed `current_version()` report 0.5.39; `pyproject.toml` declares 0.5.41. Existing discrepancy was not silently resolved. |
| Runtime | Windows local venv Python 3.11.9, PySide6 6.12.1, pyqtgraph 0.14.0, NumPy 2.4.6; project requires Python >=3.10 |
| Release status | Source-development branch only, not a packaged installer/release |

The inventory, commit history and statistics in this document compare the original baseline with the **audited application revision**, excluding this handoff's own documentation-only commit (if created subsequently). Do not compare against a moving HEAD when reproducing these totals.

Git identity was configured locally as Stormtrail. No source history was rewritten, no force-push was performed, no remote URLs were changed, and no main-branch merge was requested. This report does not copy logs, credentials, personal recordings, or third-party source code.

### Reproducible audit commands

```powershell
Set-Location 'C:\Users\cys_l\Projects\swinglab'
git status --short --branch
git rev-parse HEAD
git log --reverse --oneline 3174e1ae..2c06dfe56951240f8f53bdf17f23c62d84ecdff2
git diff --stat 3174e1ae 2c06dfe56951240f8f53bdf17f23c62d84ecdff2
git diff --name-status 3174e1ae 2c06dfe56951240f8f53bdf17f23c62d84ecdff2
git diff --check 3174e1ae 2c06dfe56951240f8f53bdf17f23c62d84ecdff2
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m pytest -q -rs
```

Source should be inspected as committed; do not assume an installed editable package matches a packaged version number. Use a clean separate checkout/worktree at the pinned SHA for independent review if necessary. Do not replace the working checkout, delete user configuration or deploy unsupported changes.

## 2. Executive status

- SL-001 through SL-013: implemented software foundations and their regression tests. Real Wii and Trackman validation remains outstanding.
- Supplemental UI and recovery patches: implemented, tested in representative offscreen Windows sizes/scales.
- SL-014 through SL-025: implemented first-pass observational visualization/review and branding features, with checkpoint snapshot and consistency limitations explicitly noted. These are not a commercial-grade redesign or a hardware-validated product.
- The user explicitly prefers **observational repeatable feedback**, not software-prescribed swing instruction: personalized references, meaningful overlays, and checkpoint snapshots are essential. Optional consistency analysis should be unobtrusive. Prescriptive drills, sound cues, and feel journaling are not active scope. Existing upstream coach/benchmark facilities were retained, not newly endorsed or made normative.
- Actual measurement accuracy, repeatability on physical boards, Bluetooth reliability, Trackman export semantics, native display use, and packaged release readiness are unverified.

## 3. Implemented changes and evidence

**Legend:** I+T = implemented with automated regression or focused test evidence; I+T* = implemented, tested for the core contract but actual integration/hardware not proven; I/partial = first iteration whose richer target is deferred. No status in this table implies real-world golf accuracy.

| Work | Implemented behavior | Verification / limitation |
|---|---|---|
| SL-001 simulator tare | Simulator bypasses automatic/manual physical tare; reset pending physical tare when switching; visible explanatory dialog and status | I+T: real Settings widget and simulated loads; physical tare still 50 readings |
| Early Settings | Scrollable settings; readable text-labeled Settings control | I+T: sizing and tare dialog tests |
| SL-002 timer | Qt precise timer, existing 16 ms UI interval | I+T: live synthetic smoke; cadence is not device sample rate |
| SL-003 compression | Completed results attached to their actual recorded sample; pre-roll retains results | I+T: recording and integration tests; existing math not physically validated |
| SL-004 timeline | Invalid, low-load and tare rows retain timestamp, sensor values, reason and explicit validity. Replay skips invalid CoP without collapsing time | I+T: CSV and timeline coverage |
| SL-005 bodyweight | Quiet stable address window; independent per-sensor 0.3 kg provisional noise threshold; normalization reset per connection/player; known simulator bodyweight | I+T*: mock reference/recalibration and interruption; physical criteria provisional |
| SL-006 simulation | Deterministic 100 Hz grid, 80 kg baseline, configurable reference load, mirrored synthetic handedness and dynamic driver/iron/chip/putt fixtures | I+T; not measured swings |
| SL-007 synchronization | Versioned sidecar UTC/monotonic anchor, event source labels, capture context, sample counts, camera timestamps, exclusive filenames; time-based pre-roll and due-sample replay | I+T*: system/clock anchor and generated video tests; physical delays unknown |
| SL-008 offline association | Normalized CSV explicit ID/time mapping; unique candidate matching, ambiguity and unmatched reporting; configurable tolerance and known clock offset | I+T*: synthetic data only |
| SL-009 board integrity | Dual board pairs fresh samples once with provisional 50 ms host receipt tolerance; individual board/device timing; preserve precision; reject uncalibrated Wii HID loads and remove unsupported temperature interpretation | I+T*: scripted board and calibration tests; actual Bluetooth packets/load conversion not validated |
| SL-010 acquisition versus rendering | Each acquired valid reading processed in order; invalid interrupts velocity, standing candidate and stability; render once per tick; standing calibration uses elapsed seconds | I+T: batch-size invariance and integration tests |
| SL-011 lifecycle | Shared manual/auto capture start and finalization; companion files close before completion sidecar; observer waits for completion or stable legacy fallback; calibration resets across sources | I+T: finalized sidecar, auto trigger, observer and reconnect tests |
| SL-012 efficiency | Rolling CoP path length subtracts expired segments; gap aware and incremental RMS; running moving averages and efficient timestamp lookup | I+T: regression and isolated microbenchmarks |
| SL-013 native Trackman UI | Swing Replay association dialog, explicit mapping and event/tolerance/offset, candidate review, non-overwriting report, unique recording replay | I+T*: normalized synthetic samples, no live vendor API |
| UI/readability audit | Wrapping toolbar, horizontally scrolling metric strip, compact tabbed dashboard, scrollable/fitted dialogs, contrast and plot label fixes, heat-map image-coordinate mapping | I+T*: offscreen DPI/theme matrix; not every native monitor/window |
| Connection hardening | Candidate open before replacing current source; partial dual failures/cancel release both candidates; force-state indicator independent of recording state, one-second stale threshold; keyboard focus and About local Git ID | I+T*: scripted failure, stale/invalid/recovery tests; native reconnect not tested |
| SL-014 heat map | Fixed relative share scale and 0–50 kg-equivalent loading option; interpolate grouped sensor regions, not literal pressure-density footprint | I+T: equal proportions and varying load regression |
| SL-015–017 visualization registry | Declarative registry, four selectable slots, lazy-created widgets, saved choices; original widgets retained; foot load indicators, grouped quadrant display and total-load curve | I+T: selector and recording-mode reparenting; alternate graphics need user feedback |
| SL-018 gallery | Same deterministic sample fans out to all eight visualization types; profile, pause, restart, speed; independent simulator | I+T: identity of sample passed to all views; independent real-use/performance check open |
| SL-019–020 references and overlays | Force-only recordings in library, manual reference flags, current/reference comparisons for L/R, front/back, total load, CoP coordinates/path; elapsed, manual impact and piecewise manual phases | I+T: comparison UI, library and alignment tests; files manually selected, not automatic segmentation |
| SL-021 checkpoints | Address/Top/Transition/Impact/Finish indices persisted; user can set/jump; side-by-side L/R table and selected nearest timestamped image; no guessed legacy video timing | I/partial: core index and UI tests; multi-camera strip/contact sheet and actual snapshot quality deferred |
| SL-022 consistency | Optional manually selected min–max envelope, only common valid support; no scoring or auto-selection | I+T: invalid support gap regression; not calibrated population statistics |
| SL-023–025 UI/branding | Studio slate palette/preset, Restore Classic Layout, application title and credits, local Git revision in About; upstream package version retained | I+T: four-theme dashboard matrix; no packaged build, license determination or independently verified original copyright statement beyond existing lineage |

### 3.1 Architectural decisions

1. **Acquisition, analysis, render cadence:** backend read loop drains up to ten readings per GUI tick; per-reading CoP/phase/torque/velocity/stance/bodyweight/stability/compression processing and recording; UI sees final valid snapshot. Cap bounds GUI work, not a throughput guarantee. It is still a monolithic main-window orchestrator, not a standalone worker pipeline.
2. **Hardware abstraction:** common `BoardBackend` and `SensorReading`. Orientation remap where owned by backend, factory calibration required for HID, separate board/MCU clocks and provisional skew matching. Per-foot/grouped loads are not a full spatial pressure mat; avoid claiming transverse forces/true torque.
3. **Measurement versus interpretation:** stable quiet bodyweight and sensor noise are independent. Retain source measurements/timestamps and validity. Derived phase and pressure-based impact are estimates. No automatic prescription based on graphics. Simulator profiles are deterministic fixtures, not a biomechanical model.
4. **Clock domains:** monotonic timestamps drive capture/replay and internal timing; anchor maps host monotonic to UTC with read uncertainty, not an external timing guarantee. Per-source event semantics distinguish pressure estimate, audio detection and Nova receipt. Offline association requires explicit time offset and tolerance, rejects ambiguous cases.
5. **Storage:** CSV plus versioned `_metadata.json` sidecar with capture context/sample coverage/events/video times, exclusive filenames, completion marker. Older recordings remain loadable. Manual references/checkpoints live in separate `_review.json` sidecars, not rewritten raw data. Legacy companion timing is not invented in the comparison inspector.
6. **User interface:** preserve classic graphics as default choices; four visualization slots use common `VisualSpec`, adapter dispatch and cached widget instances; gallery consumes one synthetic timeline. Optional Studio preset/theme. Theme and dock/UI settings stored separately from measurements.
7. **Comparison:** user-selected references are not labeled ideal or deficient. Elapsed alignment retains natural timing; manually marked impact sets zero; phase alignment intentionally changes time scale. Pointwise range is descriptive min–max only on common supported regions. No automatic extrapolation across invalid or >100 ms gaps in the comparison range.
8. **Versioning and releases:** preserve upstream version/identity for updater traceability; 1.2 is a product label; short Git revision in About. Fork-aware secure update/installer/version reconciliation is proposed, not implemented.

### 3.2 Functional entry points and data flow

| Entry point | Key responsibility |
|---|---|
| `run.py` | CLI simulator and launch configuration |
| `wbb_golf/board/{base,hid_backend,dual_wbb_backend,serial_backend,simulator}.py` | Acquire and represent timestamped load data |
| `wbb_golf/processing/{cop,filters,swing}.py` | Derive CoP, bodyweight, rolling metrics, phase |
| `wbb_golf/ui/main_window.py` | Source switching, timing, capture, render/coach dispatch |
| `wbb_golf/recording/{recorder,loader,cop_preroll,synchronization,folder_observer}.py` | Persistence, timelines, completion, pre-roll |
| `wbb_golf/ui/{playback,review_controller}.py`, camera/frame_buffer | Seek/replay and timestamped camera matching |
| `wbb_golf/launch_monitor/trackman_association.py` + `ui/trackman_association_dialog.py` | Offline normalized import/unique associations |
| `wbb_golf/ui/{visual_registry,alternative_visuals,dashboard_container,visualization_gallery}.py` | Configurable views and independent preview |
| `wbb_golf/recording/review.py` + `ui/{comparison_dialog,shot_library_dialog}.py` | Manual checkpoints, personal references, comparative analysis |
| `wbb_golf/ui/{theme,responsive_layout,settings_dialog,controls,panel_config}.py`, updater | UI styling, layout and build identity |

## 4. Regression and integration evidence

| Stage | Full suite result | Source / qualification |
|---|---:|---|
| Recovery baseline | 689 passed, 6 skipped | User-supplied original terminal output; skeleton-display and dialog mocking skips |
| SL-001–008 integration | 755 passed, 0 skipped | Historical documented full suite |
| SL-009 | 762 passed | Windows integration audit |
| SL-010 | 766 passed | Same |
| SL-011 | 769 passed | Same |
| SL-012 | 772 passed | Same |
| SL-013 | 774 passed | Same |
| Responsive UI | 775 passed | Historical full Qt offscreen run |
| Board recovery | 778 passed | Historical full Qt offscreen run |
| SL-014–025 development | 785 passed, 0 skipped | Historical complete run, 36.85 s |
| Handoff recheck | 785 passed, 0 skipped (39.15 s) | Fresh run at audited source HEAD |

No failures or skips were reported in the full suites after the original recovery. These counts measure tests, not independent feature count or code coverage. No new native hardware data, live launch-monitor service or production camera was used for this handoff.

**Offscreen UI:** five logical sizes (640×360, 900×600, 960×540, 1280×720, 1920×1080), five Qt scale factors (1, 1.25, 1.5, 1.75, 2), four themes (Dark, Light, Masters, Studio): 100 headless main-window configurations. Existing Settings tests also passed at each scale. Geometry and contrast assertions with Windows Segoe UI, toolbar buttons, 55 metric tiles, compact layout persistence and widget selection are verified. Native multi-monitor, actual OS text scaling, all dialogs and subjective readability are not exhaustively verified.

**Historical measured simulator runs (not performance guarantees):**

| Measurement | Baseline simulated | Dynamic simulated | SL-013 final smoke |
|---|---:|---:|---:|
| Wall time | 6.086 s | 10.015 s | 8.558 s |
| UI ticks | 372 | 607 | 485 |
| UI tick rate | 61.13/s | 60.61/s | 56.67/s |
| Recorded / valid samples | 609 / 609 | 1,003 / 1,003 | 858 / 858 |
| Timestamp cadence | 100 Hz | 100 Hz | 100 Hz |
| Recorded gap min/max | 10/10 ms | 10/10 ms | 10/10 ms |
| Load range | 80–80 kg | 80–165 kg | 80–165 kg |
| Completed compression ratios | 1.000, 1.000 | 1.552, 1.533 | 1.588, 1.588 |

SL-012 isolated microbenchmarks (same laptop, not full-application improvements): 20,000 rolling CoP/RMS updates at 1,500-sample window, median 5.041 s before vs 0.02145 s after; 20,000 frame lookups against 900 frames, 0.3171 s to 0.0151 s. RMS agreed to floating-point precision. Existing tests include simulated live widgets and recording, independent batch origins, forced invalid intervals, mock physical tare, and generated local MP4 review.

## 5. Outstanding defects, limitations and audit targets

Distinguish **source-confirmed limitations**, **candidate defects requiring reproduction**, and **unvalidated behavior**. No claims are made that the physical apparatus has demonstrated these failures. The independent audit should reproduce candidate defects before changing code; hardware experiments should be controlled and recorded.

| Priority/status | Area and evidence | Action/acceptance criterion |
|---|---|---|
| P0 / unvalidated | Actual Wii board connection, factory calibration, accuracy/drift and sample cadence | Follow physical validation guide, record known stable loads, repeat zero and capture each board separately then dual. Verify monotonic samples and independent clock stamps. |
| P0 / source-confirmed | `board/serial_backend.py` identity calibration fallback 1:1; no verified ADC-to-kg scale | Make uncalibrated data explicitly unavailable or require valid calibration; test known loads for actual custom serial hardware before interpreting kg. Separate from WBB fixes. |
| P0 / unvalidated | Paired host receipt times not simultaneous physical samples; 50 ms provisional skew, physical packet loss unknown | Log rates, gaps, skew distribution, rejected pairs; select tolerance only after measurement. |
| P1 / source-confirmed | `processing/swing.py` uses pct_right and right-handed thresholds; simulator alone supports mirrored profiles | Introduce explicit golfer handedness/target orientation end-to-end. Validate physical left/right versus lead/trail mappings. Do not imply current phase detection is left-handed capable. |
| P1 / source-confirmed | `ui/pressure_line.py` / balance trace fixed outlines and grouped front/back estimates; nominal board geometry not calibrated per stance; dual eight cells collapse into four grouped channels | Define per-board coordinate transform, preserve distinct 8-channel inputs where available, clarify grouped estimate and actual setup. Require geometry/board distance evidence before physical mm claims. |
| P1 / source-confirmed | `processing/torque.py` vertical-load proxy, compression relative to baseline; calculations are not measured shear, actual rotational torque, force-density map or measured impact | Clear metric legends/units and estimate labels. Validate response/repeatability, preserve underlying data. User prioritizes useful motion feedback, not laboratory precision. |
| P1 / candidate | `ui/main_window.py::_tick` filters invalid samples from rendering; classic pressure/CoP plots can connect samples across a gap; data state badge warns but plot artifacts can remain | Reproduce a valid-invalid-valid trace and long gap. Explicit break/clear behavior and truthful gaps in all classic/live/replay widgets. Do not discard timeline. |
| P1 / candidate | `ui/shot_library_dialog.py::_scan_shots` includes matching force-only CSVs directly; unlike folder observer it does not verify a completion sidecar; recording/review could race | Reproduce in-progress capture discovery, filter finalized modern recordings while handling legacy status safely. Avoid editing/reviewing unstable files. |
| P1 / candidate | `recording/review.py` loads checkpoint sample indices and stores schema v1 but doesn't bind them to a recording hash/revision; changed/reordered input can make annotations inaccurate | Add immutable recording identity and content provenance, reject or explicitly migrate stale annotations. Review sidecars separately from raw source. |
| P1 / candidate | `comparison_dialog.py::show_sample` opens/seeks video on every slider event and `RecordingReview.video_at` uses nearest timestamp; no max gap, no validated actual frame count/camera selector in this first iteration | Test sparse/incorrect video timestamps, missing files and large offsets; validate association bounds and clearly expose offset, provide camera selection/cache/debounced seek and nonblocking UI. |
| P1 / candidate | `comparison_dialog.py::refresh` overlays all loaded samples; full captured sessions may contain multiple swings. No automatically inferred or explicitly selected one-swing segment in first pass. | Add manual segment selection with immutable original timestamps, range alignment acceptance tests and useful references by club/profile/setup. |
| P1 / unvalidated | Official Trackman export has not been seen; normalized mapping may not match actual units/timezone/event semantics. No direct Trackman connection. | Obtain authorized original export, map required fields and test offsets/ambiguity; avoid proprietary API assumptions or automatic association without confidence. |
| P2 / source-confirmed | `recording/review.py` review range interpolates numeric min/max on common valid support, not a probability band or repeatability rating; reference flag but no direct marked-only picker | Provide improvement in optional review only; show count/range and time alignment, offer direct reference filtering and clear descriptive labels. |
| P2 / candidate | Lazy widget registry keeps created views updated; switching graphical history and gallery scrolling may render only visible widgets at paint cadence; real CPU/GPU load not profiled | Stress with both boards, cameras and all widgets; verify hidden/re-shown chart history, sample consistency and no UI starvation. |
| P2 / source-confirmed | `ui/comparison_dialog.py` checkpoint summary table + single selected image, not synchronized side-by-side video still grid with both views | Build user-controlled checkpoint strip/contact sheet, compare images per phase and optional export after real examples. |
| P2 / candidate | MainWindow significant shared state, bounded 10 reads per tick; error handling and cleanup after previous-backend close failure/read exceptions, repeated reconnect, recording power-off and long captures deserve tests | Fault injection, graceful recovery and resource/timer lifetime tests; separate coordinator/refactor only after characterization. |
| P2 / unvalidated | Qt offscreen native mixed-DPI transition/accessibility focus/key navigation, real camera and OBS output are not end-to-end certified | Test physical Windows monitors; resize, restore, saved layout, check captions and chart labels; native camera/OBS tests. |
| P2 / source-confirmed | Existing upstream coach benchmark tables and grades are retained; some data defaults are interpolated; user has not approved prescriptive training | Preserve default observational interpretation; consider separating optional upstream coaching UI and explicit estimate provenance. No new drill, alarm or journaling roadmap. |
| P2 / source-confirmed | Updater still compares upstream package version; source/frozen release and dependency lock reproducibility not complete; existing certificate-failure fallback merits defensive review | Design fork-aware signed/verified release process, fail closed on verification failure, version reconciliation, reproducible dependency and installer build, CI. No remote settings or releases altered for this handoff. |
| P3 / proposed | Longitudinal data, shareable reports and richer overlays | Only after user feedback. Keep output optional, annotations independent and raw captures unchanged. |

## 6. Remaining development priorities and decision gates

**Gate A (before further metric changes):** perform physical-board/Trackman protocol. Gather stable known load and session drift, repeated controlled transfers, left/right placement, raw recording + metadata/video sidecars, test log, actual Trackman export and event traceability. Confirm useful graphic feel and differences in repeated swings. Compare original and Studio presets on actual native display.

**Gate B (high value, user-approved observation):** prioritize complete manual swing segmentation, marking and selecting references, aligned curve comparison, synchronized checkpoint stills and visualization choice. Fix actual bugs surfaced by hardware or independent review in small testable changes. Keep descriptive ranges optional. Do not optimize unmeasured sensors or add dominant graphs solely because competitors do.

**Gate C (software assurance):** handle incomplete recording discovery and annotation provenance; add read/connection failures and native deployment tests; measure long-duration memory/latency/camera throughput before extracting acquisition and recording coordinator. Extend schema only with backward-compatible version handling and documented unit provenance; test lossless migration. Separate build identity from verified package updates and distribution.

**Explicitly deferred/rejected:** authoritative target/pressure drills (rejected until evidence), audible cues (rejected for shared spaces), feel journaling (deferred; user can record separately), new automated swing scoring or AI coaching, lab-grade 3D ground-reaction force claims, direct Trackman integration without actual authorized export/API access. Proposed ideas are not milestones completed.

## 7. Independent-audit checklist / handoff

1. Verify pinned baseline and HEAD, compare all commits, review full diff, test counts and raw data contracts. Check that the report's application revision is independent of a later docs-only commit.
2. Review each SL milestone against focused automated tests; reproduce failures rather than infer hardware validity. Prioritize data integrity, incomplete capture, erroneous invalid-data joins, resource cleanup, and phase/checkpoint correctness.
3. Exercise deterministic simulated data and two synthetic or real recordings with manual reference points. Compare identical swing repeated, different tempo, deliberately invalid rows, and multi-camera offsets. Assess UI at compact and normal dimensions, with both classic and alternate visuals.
4. Verify no source or license notices removed without authorization; evaluate package licensing before redistribution. No external project code was imported as part of visualization implementation based on the changed inventory; inspect for any contrary evidence. Product branding is not a software-license conclusion.
5. Independently confirm physical data capture and actual Trackman schema when available, or explicitly mark unverified. Do not present synthetic benchmark claims as actual sensor performance.
6. Provide findings with severity, source path/function and reproduction, expected versus actual behavior, proposed minimal patch and acceptance tests. Distinguish confirmed defect, tentative finding, measurement limitation and product suggestion. Avoid assigning new SL codes until owner confirms.

### Related project documents (same repository)

- [Windows baseline integration audit](windows-baseline-integration-audit.md) — historical measurements and original SL audit.
- [Physical board and Trackman validation workflow](physical-board-trackman-validation.md) — hardware and raw export instructions.
- [Offline Trackman association guide](trackman-offline-association.md) — mapping, time semantics and CLI.
- [UI readability audit](ui-readability-audit.md) — original responsive changes and validation.
- [SwingLab 1.2 visualizations and review](swinglab-1.2-visualizations.md) — usage and first-pass limits.
- [Changelog](../CHANGELOG.md).

The remaining sections provide a machine-generated complete commit history and inventory to support parallel source review.

## 8. Complete commit history (oldest first)

All 27 commits authored by Stormtrail. SL numbers were grouped in several visualization patches; the combined commits do not represent independently bisected per-milestone verification.

| Commit | Date | Subject |
|---|---|---|
| [`ff8627a`](https://github.com/Stormtrail/swinglab/commit/ff8627adfe3bf5e3e597084cf3bbf9606b096b74) | 2026-12-08 | Preserve simulated golfer load by skipping simulator tare |
| [`97afea8`](https://github.com/Stormtrail/swinglab/commit/97afea88a6280638de6610eeae976bff97eaabc2) | 2026-12-08 | Keep SwingLab Settings controls readable on short displays |
| [`8297bc7`](https://github.com/Stormtrail/swinglab/commit/8297bc78490abb074c368b47f2fa0ff45933004b) | 2026-12-08 | Show simulator tare feedback in Settings |
| [`50a36c1`](https://github.com/Stormtrail/swinglab/commit/50a36c10d658da5dd1c3eeee1f316a0c0db0d12b) | 2026-12-08 | Use a precise Qt timer for SwingLab acquisition |
| [`d3a04d6`](https://github.com/Stormtrail/swinglab/commit/d3a04d65fc01aca151249255fdb17ac83ad5e005) | 2026-12-08 | Persist swing compression results in live recordings |
| [`bed2344`](https://github.com/Stormtrail/swinglab/commit/bed23440bb05759c49b6e7fe314887f08465ea28) | 2026-12-09 | Preserve invalid readings in the SwingLab recording timeline |
| [`f6eeca9`](https://github.com/Stormtrail/swinglab/commit/f6eeca90c862b78790699def4976a456c96a0f4e) | 2026-12-09 | SL-005: Calibrate stable bodyweight without suppressing corner loads |
| [`4dbd62a`](https://github.com/Stormtrail/swinglab/commit/4dbd62a877a7ca7b181425e2b35e1ca588328de3) | 2026-12-09 | SL-006: Generate repeatable configurable synthetic swings |
| [`339e7c1`](https://github.com/Stormtrail/swinglab/commit/339e7c17f7f15eefc5e71e142616ac58859371de) | 2026-12-09 | SL-007: Persist recording synchronization and event timestamps |
| [`e7a4667`](https://github.com/Stormtrail/swinglab/commit/e7a466761db66daeb9b0d85c84245de893492662) | 2026-12-09 | SL-008: Add offline Trackman shot association framework |
| [`ab9cd68`](https://github.com/Stormtrail/swinglab/commit/ab9cd681ef7378572ed799653e74c4f19df7285e) | 2026-12-09 | Verify Windows baseline integration and document prioritized audit |
| [`a852a8f`](https://github.com/Stormtrail/swinglab/commit/a852a8f1b048b89146382f1b6973bb58d054f0cf) | 2026-12-09 | SL-009: Pair fresh dual-board readings and require calibrated HID loads |
| [`693fdfa`](https://github.com/Stormtrail/swinglab/commit/693fdfaab5ae8527c5a5cf3c296d378fad47206a) | 2026-12-09 | SL-010: Analyze every acquired sample before rendering |
| [`46652c1`](https://github.com/Stormtrail/swinglab/commit/46652c1b68c64954fd1c5f38ead50e0c8dc2bb11) | 2026-12-09 | SL-011: Consolidate capture and calibration lifecycle |
| [`a928b12`](https://github.com/Stormtrail/swinglab/commit/a928b12a091e3257d8d0c6eba0c1d92bab484adf) | 2026-12-09 | SL-012: Maintain rolling CoP metrics and efficient frame lookups |
| [`1670e45`](https://github.com/Stormtrail/swinglab/commit/1670e4523e6ebf476d5c93fb9173973ba5181ddf) | 2026-12-09 | SL-013: Expose offline shot association in Swing Replay |
| [`e37257a`](https://github.com/Stormtrail/swinglab/commit/e37257a388ab6a62d375106ea7b945262ad8d526) | 2026-12-09 | Document SL-009 through SL-013 validation and hardware requirements |
| [`1118073`](https://github.com/Stormtrail/swinglab/commit/11180734a2882c142bcb59a0ecf6a7944d8b97d4) | 2026-12-09 | Document physical board and Trackman validation workflow |
| [`49a599c`](https://github.com/Stormtrail/swinglab/commit/49a599cc5fc239d53bf4bb7eef0b96a7cd6a2c8f) | 2026-12-09 | Improve responsive UI readability and high-DPI layouts |
| [`ecc7d45`](https://github.com/Stormtrail/swinglab/commit/ecc7d45e303380fce979c46167a6f0d3e6565b4d) | 2026-12-09 | Harden failed board recovery and report live data validity |
| [`533c10d`](https://github.com/Stormtrail/swinglab/commit/533c10d7a034778779c8ef45b33ad8fbc09ffb12) | 2026-12-10 | SL-014: Use consistent heat-map scaling and identify SwingLab 1.2 |
| [`1e9195d`](https://github.com/Stormtrail/swinglab/commit/1e9195d6dcb64bb5f449acbef4b3ee7b5cbeb9dd) | 2026-12-10 | SL-015–017: Register interchangeable classic and alternative visualizations |
| [`238f1a2`](https://github.com/Stormtrail/swinglab/commit/238f1a2e69cba0f60e8f89063d93a5e0eb490821) | 2026-12-10 | SL-018: Preview all visualizations on a synchronized synthetic swing |
| [`4b94a04`](https://github.com/Stormtrail/swinglab/commit/4b94a04e118c412dc43aaa99d24be140b4f15ad5) | 2026-12-10 | SL-019–022: Compare recorded swings using personal references and checkpoints |
| [`8ebc229`](https://github.com/Stormtrail/swinglab/commit/8ebc22960fca6daf4552db93d32fceb205886021) | 2026-12-10 | SL-023–025: Add Studio theme, classic preset and review summary |
| [`e642e3f`](https://github.com/Stormtrail/swinglab/commit/e642e3f6d04ff72d17be020444cd1bac28886e88) | 2026-12-10 | Document SwingLab 1.2 visualization and review workflows |
| [`2c06dfe`](https://github.com/Stormtrail/swinglab/commit/2c06dfe56951240f8f53bdf17f23c62d84ecdff2) | 2026-12-10 | Record SwingLab 1.2 integration and DPI validation |

## 9. Complete changed-file inventory (baseline → application HEAD)

A = added; M = modified. All names, statuses and line counts are generated from Git; no deleted files are present in this snapshot. This is cumulative, not a claim that every line was authored anew.

| Status | File | Added | Removed |
|---|---|---:|---:|
| A | `CHANGELOG.md` | 85 | 0 |
| M | `QUICKSTART.md` | 3 | 0 |
| M | `README.md` | 4 | 2 |
| A | `docs/physical-board-trackman-validation.md` | 314 | 0 |
| A | `docs/swinglab-1.2-visualizations.md` | 80 | 0 |
| A | `docs/trackman-offline-association.md` | 68 | 0 |
| A | `docs/ui-readability-audit.md` | 68 | 0 |
| A | `docs/windows-baseline-integration-audit.md` | 204 | 0 |
| M | `run.py` | 17 | 2 |
| M | `tests/test_audio_trigger.py` | 4 | 0 |
| A | `tests/test_board_integrity.py` | 99 | 0 |
| M | `tests/test_cop_advanced.py` | 90 | 3 |
| M | `tests/test_folder_observer.py` | 25 | 0 |
| M | `tests/test_frame_buffer.py` | 14 | 0 |
| A | `tests/test_main_window_tare.py` | 240 | 0 |
| A | `tests/test_recording_review.py` | 39 | 0 |
| A | `tests/test_recording_sync.py` | 130 | 0 |
| M | `tests/test_review_controller.py` | 52 | 0 |
| M | `tests/test_settings_dialog_sizing.py` | 25 | 4 |
| A | `tests/test_simulator.py` | 85 | 0 |
| M | `tests/test_skeleton_view.py` | 6 | 1 |
| A | `tests/test_swinglab_integration.py` | 514 | 0 |
| A | `tests/test_trackman_association.py` | 248 | 0 |
| M | `tests/test_udp_trigger.py` | 5 | 0 |
| M | `wbb_golf/audio/trigger.py` | 2 | 0 |
| M | `wbb_golf/board/base.py` | 7 | 4 |
| M | `wbb_golf/board/dual_wbb_backend.py` | 56 | 20 |
| M | `wbb_golf/board/hid_backend.py` | 47 | 67 |
| M | `wbb_golf/board/serial_backend.py` | 3 | 2 |
| M | `wbb_golf/board/simulator.py` | 88 | 55 |
| M | `wbb_golf/camera/frame_buffer.py` | 16 | 10 |
| M | `wbb_golf/coach/collector.py` | 1 | 1 |
| A | `wbb_golf/launch_monitor/trackman_association.py` | 252 | 0 |
| M | `wbb_golf/launch_monitor/udp_trigger.py` | 3 | 0 |
| M | `wbb_golf/processing/cop.py` | 130 | 49 |
| M | `wbb_golf/processing/filters.py` | 8 | 4 |
| M | `wbb_golf/processing/swing.py` | 7 | 6 |
| M | `wbb_golf/recording/cop_preroll.py` | 12 | 5 |
| M | `wbb_golf/recording/folder_observer.py` | 38 | 6 |
| M | `wbb_golf/recording/loader.py` | 10 | 3 |
| M | `wbb_golf/recording/recorder.py` | 85 | 14 |
| A | `wbb_golf/recording/review.py` | 138 | 0 |
| A | `wbb_golf/recording/synchronization.py` | 110 | 0 |
| A | `wbb_golf/ui/alternative_visuals.py` | 101 | 0 |
| M | `wbb_golf/ui/balance_trace.py` | 4 | 0 |
| M | `wbb_golf/ui/camera_panel.py` | 2 | 0 |
| M | `wbb_golf/ui/camera_settings_dialog.py` | 3 | 1 |
| M | `wbb_golf/ui/coach_settings_dialog.py` | 10 | 5 |
| A | `wbb_golf/ui/comparison_dialog.py` | 247 | 0 |
| M | `wbb_golf/ui/configure_tiles_dialog.py` | 3 | 1 |
| M | `wbb_golf/ui/controls.py` | 53 | 17 |
| M | `wbb_golf/ui/dashboard_container.py` | 105 | 22 |
| M | `wbb_golf/ui/first_launch_dialog.py` | 20 | 9 |
| M | `wbb_golf/ui/heat_map.py` | 27 | 14 |
| M | `wbb_golf/ui/key_metrics_bar.py` | 36 | 4 |
| M | `wbb_golf/ui/main_window.py` | 330 | 201 |
| M | `wbb_golf/ui/obs_settings_dialog.py` | 3 | 1 |
| M | `wbb_golf/ui/overlay_sidebar.py` | 14 | 4 |
| M | `wbb_golf/ui/pair_dialog.py` | 7 | 3 |
| M | `wbb_golf/ui/panel_config.py` | 17 | 0 |
| M | `wbb_golf/ui/playback.py` | 11 | 21 |
| M | `wbb_golf/ui/pressure_dist.py` | 4 | 0 |
| M | `wbb_golf/ui/pressure_line.py` | 20 | 8 |
| M | `wbb_golf/ui/recording_mode_view.py` | 3 | 4 |
| A | `wbb_golf/ui/responsive_layout.py` | 108 | 0 |
| M | `wbb_golf/ui/review_controller.py` | 44 | 13 |
| M | `wbb_golf/ui/settings_dialog.py` | 44 | 5 |
| M | `wbb_golf/ui/shot_library_dialog.py` | 45 | 8 |
| M | `wbb_golf/ui/theme.py` | 69 | 5 |
| A | `wbb_golf/ui/trackman_association_dialog.py` | 249 | 0 |
| M | `wbb_golf/ui/transport_bar.py` | 2 | 2 |
| A | `wbb_golf/ui/visual_registry.py` | 96 | 0 |
| A | `wbb_golf/ui/visualization_gallery.py` | 110 | 0 |
| M | `wbb_golf/ui/weight_bars.py` | 9 | 11 |
| M | `wbb_golf/updater.py` | 16 | 0 |

**Total: 75 files, 5,244 additions, 617 deletions.**

### Focused physical testing freeze addendum

The audit application snapshot above remains pinned to 2c06dfe. Subsequent
narrow hardware-readiness patches (c5fb927, d031dc8, 5814375) enforce
unloaded/distinct physical tare, preserve native eight-corner samples and
counts, export pairing diagnostics, reject uncalibrated serial measurements
and break visual histories on invalid data. See
[physical testing freeze](physical-testing-freeze.md) for reproduction,
exact data contracts, limitations and the efficient physical test sequence.

Final application/test revision following the focused pass: b8f31e0. Full
suite: 791 passed, zero skipped (54.09 seconds). Feature freeze now active
pending physical board diagnostics and recordings.
