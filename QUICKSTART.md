# SwingLab Quickstart Guide

Welcome to Shanktuary Swing Lab — a real-time golf swing analyzer that reads force data from balance boards, streams video from USB cameras with pose detection, and connects to Nova launch monitors.

This guide walks you through setup, connecting your hardware, and a tour of every feature.

---

## 1. Installation

### Windows (Installer)

Download the latest `ShanktaurySwingLab-Setup-*.exe` from [Releases](https://github.com/ShanktuaryGolf/SwingLab/releases) and run it. The installer handles everything.

### From Source (Any Platform)

```bash
pip install -r requirements.txt
python run.py
```

Optional extras:
```bash
pip install -r requirements.txt[camera]  # USB cameras + pose detection
pip install -r requirements.txt[nova]    # Nova launch monitor support
```

### Try It Without Hardware

```bash
python run.py --simulate
# Repeatable dynamic test swing with a 100 kg golfer:
python run.py --simulate --simulate-bodyweight-kg 100 --simulate-profile driver
# Optional: --simulate-handedness left to mirror pressure shifts.
```

This launches with synthetic force data so you can explore every panel, record, and review without any hardware connected.

---

## 2. Connecting a Balance Board

### Wii Balance Board (Windows)

1. Turn the board over and press the **red sync button** inside the battery compartment. The blue LED will start blinking.
2. In SwingLab, click the **gear icon** (Settings) in the toolbar.
3. Click **Pair Board** — this opens the Windows Bluetooth pairing dialog. Select "Nintendo RVL-WBC-01" and pair it.
4. Close the Settings dialog. Click **Connect** in the toolbar.
5. The status bar turns green and shows the board weight when connected.

**Tips:**
- The board auto-disconnects after ~10 minutes of inactivity. Just press any button on it and click Connect again.
- If pairing fails, remove the device from Windows Bluetooth settings and try again.

### Wii Balance Board (Linux)

1. Press the red sync button on the board.
2. Pair via your system's Bluetooth manager (or `bluetoothctl`):
   ```bash
   bluetoothctl
   scan on
   # Wait for "Nintendo RVL-WBC-01" to appear
   pair XX:XX:XX:XX:XX:XX
   connect XX:XX:XX:XX:XX:XX
   ```
3. In SwingLab, click **Connect** — the app detects the board via evdev.

### Dual Wii Balance Boards (One Per Foot)

1. Pair and connect both boards.
2. SwingLab detects two boards and opens an assignment dialog — step on each board when prompted to assign left/right.
3. Per-foot pressure data is now available (left foot front/back, right foot front/back).

### Custom Force Plate (ESP32 + USB)

1. Plug the board into USB.
2. Click **Connect** — the app auto-detects the serial port (CP210x, CH340, or Espressif USB).

### Tare (Zero the Board)

After connecting, click **Tare** in the toolbar with nothing on the board. This zeros out any sensor bias so your readings start clean.

---

## 3. Your First Swing

Once the board is connected and tared:

1. **Step on the board** in your normal address position. The dashboard panels light up with live data.
2. **Calibrate your stance** — Click **Calibrate Stance** in the toolbar. Shift your weight fully left, hold for 1 second, then fully right and hold. The app measures your stance width.
3. **Take a swing** — Watch the Phase indicator cycle through: Address, Backswing, Transition, Downswing, Impact, Follow-Through.

That's the live view. Now let's record it.

---

## 4. Recording and Review

### Record a Swing

1. Click **Recording Studio** in the toolbar — the layout switches to a recording-focused view.
2. Click **Start Recording** — the indicator turns red.
3. Take your swing.
4. Click **Stop Recording** — review mode opens automatically.

### Review Your Swing

The transport bar appears at the bottom:

| Control | Action |
|---------|--------|
| **Space** | Play / Pause |
| **Right Arrow** | Step forward one frame |
| **Left Arrow** | Step back one frame |
| **Slider** | Scrub to any point |
| **Speed button** | Cycle: 0.25x, 0.50x, 0.75x, 1.0x |
| **Escape** | Exit review |

### Auto-Trigger (with Nova Launch Monitor)

When your Nova is connected and you're in Recording Studio:
- The status shows **AUTO ARMED** in green.
- Hit a shot — the Nova triggers recording automatically with ~3 seconds of pre-roll already captured.
- Recording stops 1.5 seconds after impact.

### Audio Trigger (No Launch Monitor Needed)

If you don't have a Nova, enable the audio trigger in **Settings > Integrations**:
- Set a microphone threshold (default 0.25).
- The sound of club impact triggers recording automatically.
- Same pre-roll capture as the Nova trigger.

### Replay a Saved Swing

Click **Swing Replay...** in the toolbar and select a CSV file. Matching video files are loaded automatically.

---

## 5. Adding Cameras

1. Click **Camera** in the toolbar (or **+ Add Camera** in the Camera panel).
2. Select a USB camera from the dropdown.
3. For a second angle, click **+** again — both cameras appear side-by-side.

### Camera Settings

Click the **Settings** button on each camera tab to configure:
- **Resolution** — 640x480 up to 1920x1080
- **FPS** — 15 to 240 (hardware dependent)
- **Rotation** — 0, 90, 180, or 270 degrees

### Camera Overlays

The sidebar on the Camera panel has four toggles:

| Toggle | What It Shows |
|--------|---------------|
| **Skeleton** | Green lines connecting body joints with yellow dots at each landmark |
| **COM** | Magenta crosshair showing your whole-body center of mass |
| **Angles** | Hip rotation, shoulder rotation, X-factor, and spine angle readouts |
| **Trail** | Club head path traced over time (cyan = left, orange = right) |

### Drawing on Video

Each camera tab has annotation tools:
- **Line, Circle, Freehand** drawing tools with color selection
- **Undo / Clear** to remove strokes
- Annotations appear during review playback too

---

## 6. Dashboard Panels

The dashboard has **8 dock panels** you can drag, rearrange, float, or hide.

### Force Plate Panels

| Panel | What It Shows |
|-------|---------------|
| **Line of Pressure** | Two foot outlines with CoP dots connected by a line — shows pressure shifting between feet during your swing |
| **Pressure Trace** | Top-down board view with a color-coded trail showing your center of pressure path over the last 2 seconds |
| **Heat Map** | 2D color map of pressure distribution across the board — red = high pressure, blue = low |
| **Balance** | Scrolling graph of left vs. right weight balance over time |
| **Pressure** | Scrolling graph of left % vs. right % weight distribution |

### Camera & Pose Panels

| Panel | What It Shows |
|-------|---------------|
| **Camera** | Live camera feed(s) with skeleton, CoM, angle, and trail overlays |
| **Skeleton** | Clean stick-figure view on a dark background — no camera feed, just pose and CoM |

### Launch Monitor Panel

| Panel | What It Shows |
|-------|---------------|
| **Launch Monitor** | Ball data (speed, spin, launch angles) and club data (path, face angle, AoA) from your Nova, plus shot history |

### Rearranging Panels

- **Drag** any panel by its title bar to move it.
- **Float** a panel by dragging it outside the window. Click **Dock** to snap it back.
- **Right-click** the dashboard background for a context menu to show/hide panels or reset the layout.
- Your layout is saved automatically.

---

## 7. Key Metrics Bar

The horizontal bar below the toolbar shows live numbers. Default tiles:

| Metric | What It Means |
|--------|---------------|
| **Phase** | Current swing phase (Address, Backswing, Transition, Downswing, Impact, Follow-Through) |
| **Weight (kg)** | Total load on the board |
| **L / R (%)** | Left/right weight balance |
| **CoP Speed** | How fast your center of pressure is moving (mm/s) |
| **Torque (Nm)** | Rotational torque — positive = backswing direction, negative = downswing |

**Customize:** Right-click the metrics bar > **Configure Tiles...** to choose from 35+ metrics across Force Plate, Nova, and Camera categories.

---

## 8. Swing Coach

SwingLab includes an AI-powered swing coach that analyzes each swing automatically.

### How It Works

After every swing (when the Follow-Through phase ends), the coach:
1. **Detects faults** — reverse pivot, late weight shift, loss of posture, early extension, sway/slide
2. **Compares to benchmarks** — rates your metrics against amateur and elite golfer data by handicap
3. **Scores your swing** — 0-100 with deductions for faults and bonuses for benchmark performance
4. **AI narrative** (optional) — if configured with a Claude API key, generates natural language coaching feedback

### Player Profiles

Click the **profile dropdown** in the toolbar to switch between students. Each profile stores:
- Gender and handicap (for benchmark comparison)
- Session history and trends
- Individual fault patterns

---

## 9. Settings

Click the **gear icon** in the toolbar:

| Setting | What It Does |
|---------|--------------|
| **Pair Board** | Open Bluetooth pairing dialog (Windows) |
| **Power Off Board** | Turn off the balance board to save batteries |
| **Board Orientation** | Landscape (default) or Portrait mode |
| **Audio Trigger** | Enable microphone-based auto-recording |
| **Auto-play Recordings** | Automatically replay new recordings from the data folder |
| **Theme** | Dark or Light mode (also togglable via sun/moon icon in toolbar) |

---

## 10. Keyboard Shortcuts

| Key | Action |
|-----|--------|
| **Space** | Play / Pause (review mode) |
| **Right Arrow** | Step forward one frame |
| **Left Arrow** | Step back one frame |
| **Escape** | Exit review or recording studio |

---

## What Gets Saved

Each recording creates files in your data directory (`~/data/` or the configured path):

| File | Contents |
|------|----------|
| `swing_TIMESTAMP.csv` | Force plate data at 60 Hz (CoP, torque, compression, per-foot breakdown) |
| `swing_TIMESTAMP.mp4` | Camera video (multi-camera: `_cam_0.mp4`, `_cam_1.mp4`) |
| `swing_TIMESTAMP_shots.json` | Nova shot data (ball speed, spin, launch angles, club data) |
| `swing_TIMESTAMP.trc` | Pose landmark data (compatible with Kinovea, OpenSim) |

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Board won't connect | Remove it from Bluetooth settings and re-pair. Make sure the blue LED is blinking (press sync button). |
| Camera shows black | Check if another app is using the camera. Try a different USB port. |
| Pose skeleton missing | MediaPipe model downloads on first use — check your internet connection. The model is cached in `~/.cache/wbb-golf/`. |
| Swing phases not detecting | Make sure you're standing on the board with >30 kg. The phase detector needs clear weight shifts. |
| Nova not found | Ensure your Nova and computer are on the same network. The app discovers it via Zeroconf/mDNS. |

---

## Full Documentation

| Doc | Contents |
|-----|----------|
| [INSTRUCTIONS.md](INSTRUCTIONS.md) | Complete reference — all panels, metrics, overlays, calibration |
