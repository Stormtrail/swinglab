# Physical-board and Trackman validation workflow

Prepared for the Windows development branch, based on local validation
through SL-013 (commit `e37257a`). Allow approximately 60–90 minutes for
the complete procedure. If time is limited, prioritize stages 1–5 and one
short Trackman block.

## 0. Prepare the session

- Label the two boards **A** and **B** with removable labels. Record which
  board is physically under the left and right foot in every dual-board run.
  Use fresh batteries, a stable non-slip level surface and the same
  orientation throughout. Photograph the board placement, spacing and
  orientation. Use only stable reference loads and ordinary controlled
  motions within the equipment's intended loading conditions. Avoid jumps,
  stomps, intentionally concentrated heavy loads or unstable mounting.
- Identify two or three manageable known reference masses, ideally including
  a small load (for example 5–10 kg) and a larger load (for example 10–20 kg).
  Note the measured mass and scale precision, or the labeled mass if no scale
  is available. Include any load-distribution pad in the reference mass.
- Measure your clothed standing mass using a separate scale, preferably in
  the same footwear. Record the value and units.
- Verify automatic clock synchronization on the SwingLab and Trackman PCs
  if available. Record the local time, UTC offset and whether they are the
  same computer. Avoid correcting the clock during the session.
- Ask the facility for permission to save your own Trackman practice session
  and export the original shot CSV. Check that data will be retained before
  hitting the test shots.

In PowerShell:

```powershell
cd 'C:\Users\cys_l\Projects\swinglab'
git status --short --branch
git log -1 --oneline
[DateTimeOffset]::Now.ToString("o")
Get-TimeZone
.\.venv\Scripts\python.exe run.py
```

Do not use `--simulate` for the hardware runs. Keep a session note with the
commit, Windows version, date, timezone, board labels, battery condition,
reference masses, board spacing and Trackman/TPS version or model if known.

### Capture procedure used in every stage

1. In Settings, turn off **Auto-play new recordings** and keep the audio
   trigger and cameras off until the stage calls for them.
2. Click **Recording Studio**, then **Start Recording**. Allow a few seconds
   at the beginning, perform the labeled test, then leave a short gap before
   **Stop Recording**. Wait for the saved message. Exit review if it opens.
3. Note the file's original timestamp tag and its run label in the test log.
   The development recordings are under
   `C:\Users\cys_l\Projects\swinglab\data`.
4. Keep each CSV with every companion sharing its exact stem. Copy the group
   after completion into a separate session folder; preserve original names.
   A session can contain multiple runs in one folder as long as the manifest
   maps every run label to the original file stem.

The `_metadata.json` sidecar contains UTC/monotonic anchors, event source,
capture context, sample counts and optional video frame timestamps. It is
finalized when capture stops normally. A CSV alone is insufficient for
cross-device timing.

## 1. Single-board A — connection, zero and drift

1. Connect only board A; leave B inactive. Press the physical sync button
   if pairing is needed. Open **Settings > Pair Board**, complete the Windows
   connection steps, then **Settings > Connect Board**.
2. Verify the app reports an active board with no calibration error. If it
   reports factory calibration unavailable, save the exact error and log.
   Do not proceed with load measurements on that board until connection is
   resolved.
3. Keep the board entirely unloaded while automatic tare runs.
4. Start run **A01 — unloaded/tare**. With nothing on the board, click
   **Settings > Tare** during the active recording; close Settings and wait
   for Tare complete. Stay off the board for 20–30 seconds. Stop recording.
5. Check that legitimate low-load/empty intervals may show unavailable CoP.
   The CSV should preserve the sensor readings and invalid reasons anyway.

Collect A01 CSV and metadata, an error screenshot if applicable, and note
time from connect to tare complete. We will calculate observed sample rate,
timestamp gaps, raw unloaded offset and post-tare drift.

## 2. Single-board A — known load and orientation

Record **A02 — centered loads** using the following sequence.

- Empty 5 seconds.
- Center the first known mass for 10 seconds.
- Remove it for 5 seconds.
- Center the second known mass for 10 seconds.
- Remove it for 5 seconds.
- Repeat the first mass for 10 seconds, then empty for 5 seconds.

Record **A03 — location** with one manageable known mass. Hold it at the
center, near the marked front, back, left and right positions for 5–8 seconds
each, with an unloaded gap between placements. Use the same orientation and
stable load placement. Photograph or sketch the marked locations and log
their approximate offsets from center.

Expected: summed load should track the reference mass and return near zero;
relative CoP and percentages should follow the physical direction. The
actual magnitude, bias, repeatability and any noise suppression will be
evaluated from the raw sensor data. We have no validated error tolerance yet.

## 3. Single-board B — repeat

Close the recording, power off/disconnect A, and connect B independently.
Repeat stages 1 and 2 as **B01**, **B02**, and **B03**, using the same masses,
placement and durations. Record any differences, including whether Windows
reports two devices or errors connecting either board.

## 4. Dual-board assignment and synchronization

1. Stop any active recording. Connect both boards. If assignment appears,
   follow the prompts carefully and confirm A/B physical left/right roles.
2. Empty both boards and wait for automatic tare to complete.
3. **D01 — dual empty:** record a manual tare while both boards are unloaded,
   then capture 30 seconds empty.
4. **D02 — asymmetric reference:** record 5 seconds empty, known mass on
   left only 10 seconds, empty 5 seconds, same mass on right only 10 seconds,
   empty 5 seconds, then a known mass safely on each board for 10 seconds.
   Write down the individual masses and placement.
5. **D03 — dual stability:** leave both boards unloaded or with stable
   known loads for 30–60 seconds. Do not change their setup during the run.
6. Optional, unloaded **D04 — board loss/reconnect:** during a recording,
   safely stop one board's transmission using its ordinary power or
   Bluetooth controls, wait about 5–10 seconds, then stop the recording.
   Note which board and wall-clock time. Reconnect outside recording and
   capture a fresh tare. If the app freezes or exits, preserve logs and any
   partial files. Do not force a disconnect while standing or swinging.

We will check the CSV `left_timestamp` and `right_timestamp` separately,
pairing skew, real combined rate, gaps and duplicates. The software's 50 ms
host-time pairing tolerance is provisional. The simulator's 100 Hz rate is
not an expected hardware rate. Missing paired readings may appear as time
gaps rather than invalid CSV rows; this is valuable evidence.

## 5. Standing and weight transfer (no Trackman needed)

1. Remove all reference loads. Manually tare again while unloaded. This
   resets bodyweight calibration before using your own measured standing mass.
2. In the key metrics bar, right-click and configure **Body Wt (kg)** and
   **Force (%BW)** if those tiles are not visible.
3. **S01 — standing calibration:** start recording empty, step gently onto
   both boards in your ordinary square stance, hold still 15 seconds,
   step off 5 seconds. Repeat once. Note the displayed bodyweight, or take
   a screenshot if it calibrates; compare with the independent scale.
4. **S02 — standing verification:** after the app has a stable bodyweight
   reference, start another recording. Hold 15 seconds, shift moderately left,
   hold 5 seconds, return to center, shift moderately right 5 seconds, then
   center again. Add gentle front/back shifts with both feet stable. Stop
   and note directions and any unexpected phase or force value. The reference
   at capture start is in the sidecar.
5. If desired, test the app's separate **Calibrate Stance** function only
   after reliable measurements have been verified.

Expected: stable standing normalized force around 100% BW, plausible
left/right and fore/aft trends, no invented load while unloaded. We will
measure offset, bias, drift, normalized loading and false phase transitions.

## 6. Camera and audio alignment

Before hitting balls, add cameras using the Settings/Camera controls. Use
front-on and down-the-line views if two cameras are available. Record the
camera identities, resolution and configured FPS. Keep camera placement
consistent and the golfer visible.

- **V01 — camera only:** manual recording of 20 seconds. Make a clearly visible
  hand clap or another brief visual marker near the start and end. If two
  cameras are available, ensure both see the marker. Stop and replay.
- **V02 — camera plus audio:** begin manual capture, then enable **Start Audio**
  in Settings. Repeat the visible markers with a few seconds between them;
  stop after 20 seconds. These markers may legitimately be detected as audio
  triggers. Note the marker sequence in the log; turn audio off when finished.
- Record any camera buffering problems, lag, synchronization differences or
  missing frames. If permitted, a phone recording with audible claps can
  provide a separate reference. Retain SwingLab MP4 files and metadata.

We will compare frame timestamps and audio threshold events. The audio block
receipt time is a detection estimate, not a direct physical impact timestamp.

## 7. Trackman practice validation

Use Shot Analysis rather than a scoring round for the test. Confirm your own
session will retain results and can be exported. Record model, TPS version,
session name/date, club and units. If the facility uses another time zone or
the Trackman PC differs from the SwingLab laptop, note that explicitly.

### T01 — individual shots (ground truth)

1. Choose one club (for example a 7-iron) and start with ordinary controlled
   swings. Use the same setup and ball type throughout the block.
2. For five to ten shots, make **one separate SwingLab manual recording per
   intended shot**. Start 3–5 seconds before the swing and stop 3–5 seconds
   after the shot and follow-through.
3. After each attempt, write down the intended shot number, original
   SwingLab file stem, club, Trackman shot index or displayed time, whether
   Trackman detected it, and any unusual outcome. Preserve misses and
   duplicate readings rather than deleting them.
4. Use the audio trigger during active manual recordings only if V02
   succeeded; optionally record synchronized cameras during these captures.

### T02 — continuous session (matching stress test)

Record a single 60–90 second block of three to five swings with distinct
pauses (roughly 12–20 seconds). Note shot order, club, any practice swings,
misses or false detections. If safe, record one separately labeled dry
practice swing as a negative-control run with no Trackman ball shot.

### T03 — optional automatic capture

After the manual blocks are complete, test audio-triggered capture with two
or three controlled shots. Wait for the automatic recording to finalize and
re-arm before each next shot. Document false/missed triggers. Trackman has
no direct live trigger integration in this build, so the microphone is the
independent trigger source. Keep all generated capture files.

## 8. Export Trackman data

Trackman's official TPS help describes the following authorized workflow:

1. In TPS, open **Practice > Shot Analysis** and locate the intended session
   or use its current live session.
2. For saved sessions, use **Shot Library** to select/load the session.
   Select the test shots.
3. Set the view selector to **Table View**, then select the export command.
4. Choose the available CSV export format (prefer **Trackman CSV** if
   offered), save and retain the original file.

See [Trackman TPS CSV export instructions](https://support.trackmangolf.com/hc/en-us/articles/12985883274139-Shot-Analysis-How-To-Export-A-CSV-File-From-TPS)
and [Trackman data saving modes](https://support.trackmangolf.com/hc/en-us/articles/37850448063387-Shot-Analysis-Understanding-Data-Saving-in-Public-vs-Private-Mode).
Facility permissions and modes may affect the exact workflow. Use the
authorized export method available to your own session.

Collect all available original fields, particularly:

- Shot identifier, shot order, session identifier/date, timestamps and their
  timezone or clock meaning (if exported).
- Club and ball identifiers; ball speed, club speed, smash factor, attack
  angle, club path, face angle, launch angles, spin rate/axis, carry, total
  distance and dispersion fields, with original units.
- Screen captures of the session and shot list if timestamp or ID data is
  missing from the CSV. Include available original report files if useful.

Keep the export untouched. If it lacks absolute timestamps, the T01 manifest
still allows manual reference associations and a schema analysis. Do not
invent missing timestamps or clock offsets. The current SwingLab interface
accepts explicitly mapped CSV columns with offset-aware ISO 8601 times;
we will determine whether a Trackman-specific adapter is needed after
inspecting your original export.

## 9. Data package for analysis

Create a folder such as `SwingLab_Hardware_YYYYMMDD`. Organize copies, keeping
the original names of recording companion files:

```
SwingLab_Hardware_YYYYMMDD/
  session_notes.txt
  run_log.csv
  swinglab/
    swing_YYYYMMDD_HHMMSS.csv
    swing_YYYYMMDD_HHMMSS_metadata.json
    swing_YYYYMMDD_HHMMSS_cam_0.mp4   (if captured)
    swing_YYYYMMDD_HHMMSS_cam_1.mp4   (if captured)
    ... additional matching files (.trc, .kva, _shots.json if present)
  trackman/
    original_export.csv
    session_report_or_screenshots/
  evidence/
    board_setup_photos/
    timing_reference/
    swinglab_log/
```

The development log is at
`C:\Users\cys_l\Projects\swinglab\logs\shanktuary.log`; collect the
relevant session portion or log file(s) after the program closes. Include
partial files and relevant error messages rather than silently excluding
failed runs. Omit account credentials, API keys and unrelated personal data.

### Run log example

Record simple notes as you go, then enter them in a text file or CSV. Retain
the exact recording stem rather than renaming the original data.

| Run | Original recording stem | Board/setup | Mass/club | Event sequence or shot ID | Notes |
|---|---|---|---|---|---|
| A01 | swing_... | A, landscape | Empty | tare, then 30s idle | status/error |
| D02 | swing_... | A left/B right | 10 kg, etc. | empty/left/right/both | measured masses |
| T01-01 | swing_... | dual, camera/audio | 7 iron | Trackman #1 | detected/failed |

Add start time and timezone, each placement/marker approximate elapsed time
if possible, individual plate assignment, actual sample count if visible,
and photos/screenshots as needed.

## 10. What we will evaluate from the package

| Area | Analysis |
|---|---|
| Single board | Zero offset, drift, reference-load error, repeatability, center/edge direction, sensor precision |
| Dual board | Individual timestamps, skew distribution, real pair cadence, data gaps/loss, stale or duplicate readings, left/right assignment |
| Standing | Bodyweight accuracy, stability criterion behavior, normalized force and drift threshold |
| Swing | Force and CoP profiles, phase estimates, peak/loading ratios, compression consistency and invalid readings |
| Synchronization | Video timestamp offsets, frame cadence and audio trigger delay relative to visible markers |
| Trackman | Export schema/units and time semantics; confirmed shot-to-swing mapping, unmatched events and defensible clock-offset estimates |

If either physical board fails connection or known-load checks, stop the
combined-board/swing stages until the issue is understood. The early
diagnostic files are sufficient to start troubleshooting. A first
successful capture with known reference loads matters more than many
unvalidated swings.
