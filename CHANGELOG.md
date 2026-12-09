# Changelog

## Unreleased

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
