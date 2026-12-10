# UI readability and pre-hardware audit

## Scope and evidence

This is a Windows-oriented, Qt offscreen regression audit, not a claim of
validation on every physical monitor. The main window was tested at 640×360,
900×600, 960×540, 1280×720 and 1920×1080 **logical** pixels, in Dark, Light and
Masters themes, with scale factors 1.0, 1.25, 1.5, 1.75 and 2.0 (75 combinations).
The tests load the installed Segoe UI font on Windows, check toolbar text
against actual font metrics, verify semantic colors against a 4.5:1 contrast
target, compact dashboard tabbing/restoration and all configured metric tiles.
Settings sizing tests ran at each scale as well. Screenshots were reviewed at
150% scale, including a 640×360 compact window.

## Corrected

- Toolbar wraps without chopping labels; long status text elides with a full
  tooltip. Settings and Details remain clearly identified.
- Metric strip scrolls horizontally, rather than imposing a multi-thousand
  pixel window width when all 55 metrics are enabled.
- Compact dashboard switches to tabbed panels and restores the normal layout
  when enlarged; detailed metrics and overlay controls scroll.
- Settings, coaching, camera, OBS, pairing, first-launch, display configuration,
  shot library and Trackman association dialogs have more appropriate sizing
  and/or scrolling. Recording studio controls wrap and speed labels fit.
- Native widgets, plot axes and semantic text use theme-aware colors.
- Pressure-line labels stay within the plot, and the heat-map image is mapped
  to the board's coordinates after setting the image, avoiding a misleading
  stretched image or axis scale. Corner identifiers have contrasting backing.

## Remaining verification and prioritized follow-ups

1. Native Windows: repeat compact/fullscreen use, maximize/restore and move
   between 100%, 125%, 150% and 200% monitors; check OS text scaling, keyboard
   tab navigation, scrollbars, dialogs, camera and replay during a real session.
   Offscreen Qt cannot establish native multi-monitor behavior or subjective
   readability at different viewing distances.
2. Hardware: follow [the physical validation protocol](physical-board-trackman-validation.md)
   and retain raw recordings and logs. In particular test partial dual-board
   connection failures, recovery, assignments and tare, then Trackman CSV
   timing/mapping with real exports. Do not tune thresholds absent measurements.
3. Later measured performance work: profile acquisition, analysis and render
   timing with both boards and cameras; only then optimize hotspots. Keep
   changes to compression mathematics and timing separate from visual changes.
4. Additional UI polish: review long player/recording names, first-launch
   flow on small displays, accessibility focus/order, and the proportional
   dock layout after repeated compact/normal transitions with custom layouts.
   No automatic changes to stored user layouts or hardware calibration beyond
   the intended compact presentation behavior.

No connected hardware, Trackman account, remote settings or production capture
files were changed by this audit.

## Final pre-hardware hardening (December 9, 2026)

- A failed new board connection retains the previous working backend. Both
  dual-board candidates are closed after cancellation or partial-open failure.
- The toolbar has an independent force-data status. Invalid, stale (one second
  without readings), and disconnected states explicitly qualify the retained
  last valid values; recording and connection messages remain independent.
- Visible keyboard focus styling and accessible toolbar combo names, plus a
  regression for saving the normal dock state while compact.
- Settings About shows the checked-out short Git revision for source builds,
  separately from the installed upstream version.
- Final automated result: **778 passed, zero skipped**. At each of 100%, 125%,
  150%, 175% and 200% the responsive/dashboard and settings checks passed
  (six tests per scale). The remaining validation is native mixed-DPI and
  real hardware/Trackman, as detailed above.
