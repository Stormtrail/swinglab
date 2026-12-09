# Offline Trackman shot association

SwingLab can associate imported launch-monitor shot times with timestamped force
recordings. This is an offline foundation for Trackman integration. Actual
Trackman export schemas and iO interoperability still require verification with
an authorized sample. No network connection or Trackman API is used.

## Prepare an import

Export the shots through the available authorized workflow. Supply a normalized
CSV with unique shot IDs and offset-aware ISO 8601 timestamps, for example:

| shot_id | shot_utc | ball_speed_mph |
|---|---|---|
| shot-001 | 2026-12-09T18:00:03.200Z | 147.5 |

The timestamp must represent the relevant shot time, with its UTC offset
explicit. Retain any additional launch-monitor fields; they are copied as
original strings in the output. This utility does not infer units or adjust
values. Understood alternative column names can be passed on the command line.
If the source uses local timestamps without an offset or a different date
format, normalize them with the correct timezone before importing.

## Associate recordings in SwingLab

Open **Swing Replay...** and choose **Associate Trackman CSV...** in the shot
library. Select a normalized shot CSV, recording directory, ID/timestamp
columns, event source, match tolerance, and any measured clock offset. Find
associations, inspect original fields and candidate events, save a new JSON
report, or open a uniquely matched SwingLab recording. Ambiguous associations
remain candidates for review; they are not opened automatically.

### Command-line alternative

From the SwingLab checkout, using the existing environment:

```powershell
.\.venv\Scripts\python.exe -m wbb_golf.launch_monitor.trackman_association shots.csv data --output associations.json
```

Use `--id-column` and `--timestamp-column` if your normalized import uses other
headers. The default event source is the estimated pressure-phase impact.
Select `--event-source audio_threshold` or `--event-source nova_udp_receipt`
only if the relevant trigger timing was recorded and its latency is understood.

`--tolerance-seconds` defines the maximum time difference for a candidate
(default 1 second). `--clock-offset-seconds` adds a known correction to the
imported shot times. The default offset is zero. Do not invent a clock correction
merely to obtain matches.

A shot is automatically matched only if there is exactly one candidate
impact within the tolerance and that impact is not a candidate for another
shot. The report lists all candidate events for ambiguous shots, and lists
unmatched shots and the reason for skipping recordings without usable metadata.
Multiple distinct impacts in one continuous recording can match distinct shots.

The JSON report references the recording CSV, event number and time, the
signed time difference (event UTC minus corrected shot UTC), and available
video references. The original CSV and recording files are preserved.

## Timing and limitations

Recording sidecars contain a paired UTC and local monotonic clock anchor.
Pressure-phase times are estimates. Audio block detection and network receipts
can include latency. The host clock may also differ from the launch monitor.
The matching tolerance and signed differences should be reviewed before treating
an association as confirmed. Legacy captures without synchronization metadata
are reported as skipped.
