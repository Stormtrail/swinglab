# Shanktuary Swing Lab — User Guide

> **First time here?** See [QUICKSTART.md](QUICKSTART.md) for a 60-second getting-started guide.

## What Is It?

Shanktuary Swing Lab is a real-time golf swing analyzer. It reads force data from Wii Balance Boards, streams video from USB cameras with pose detection, and connects to Nova launch monitors — all in one dashboard.

---

## Getting Started

### Launch the App

```bash
python run.py
```

To test without hardware, use the built-in simulator:

```bash
python run.py --simulate
```

---

## Connecting Hardware

### Wii Balance Board

1. **Pair** (Windows only) — Click **Pair** in the toolbar to open the Bluetooth pairing dialog.
2. **Connect** — Click **Connect** to link to the board. The status bar turns green when active.

### Cameras

1. Click **Camera** in the toolbar (or the **+ Add Camera** button in the Camera panel).
2. Select a USB camera from the list.
3. To add a second camera, click **+** again — both appear side-by-side.
4. Per-camera settings (resolution, FPS) are available via the **Settings** button on each camera tab.

### Nova Launch Monitor

The app discovers your Nova automatically over the network. When connected, the status bar shows **Nova connected** in green, and shot data flows into the Launch Monitor panel and key metrics bar.

---

## The Dashboard

The dashboard is made up of **8 dock panels** you can drag, rearrange, float, and toggle on or off.

### Top Row (default)

| Panel | What It Shows |
|-------|---------------|
| **Line of Pressure** | Two foot outlines with CoP dots connected by a dashed line — shows how your pressure shifts between feet. |
| **Camera** | Live camera feed(s) with optional skeleton, CoM, angle, and trail overlays. |
| **Skeleton** | Clean stick-figure view of your pose on a dark background — no camera feed, just the skeleton and CoM marker. |
| **Pressure Trace** | A top-down board outline with a color-coded CoP trail showing your center of pressure path over the last 2 seconds. |

### Bottom Row (tabbed, default)

| Panel | What It Shows |
|-------|---------------|
| **Heat Map** | 2D color map of pressure distribution across the board surface. |
| **Balance** | Scrolling graph of left vs. right foot front/back balance over time (blue = left, red = right). |
| **Pressure** | Scrolling graph of left % vs. right % weight distribution over time. |
| **Launch Monitor** | Ball data (speed, spin, launch angles) and club data (path, face, AoA) from your Nova, plus shot history. |

### Rearranging Panels

- **Drag** any panel by its title bar to reposition it.
- **Float** a panel by dragging it out of the window. A **Dock** button appears to snap it back.
- **Right-click** the dashboard background to open the context menu:
  - **Panels** — Check/uncheck panels to show or hide them.
  - **Reset Layout** — Restore the default arrangement.

Your layout is saved automatically and restored on next launch.

---

## Key Metrics Bar

The horizontal bar below the toolbar shows live numbers at a glance. Default tiles:

- **Phase** — Current swing phase (Address, Backswing, Transition, Downswing, Impact, Follow-Through)
- **Weight (kg)** — Total load on the board
- **L / R (%)** — Left/right weight balance
- **CoP Speed** — Center of pressure velocity in mm/s
- **Torque (Nm)** — Rotational torque

### Customizing Tiles

Right-click the metrics bar and select **Configure Tiles...**

- Move metrics between the **Available** and **Active** lists.
- Reorder with the arrow buttons.
- Over 35 metrics available across Force Plate, Nova Ball, Nova Club, and Camera/Pose categories.
- Click **Reset Defaults** to go back to the original set.

---

## Camera Overlays

The sidebar on the left side of the Camera panel has four toggles that control what's drawn on the video:

| Toggle | What It Does |
|--------|--------------|
| **Skeleton** | Green lines connecting body joints, yellow dots at each landmark. |
| **COM** | Magenta crosshair showing your whole-body center of mass. |
| **Angles** | Semi-transparent readout of hip rotation, shoulder rotation, X-factor, and spine angle. |
| **Trail** | Club head path traced over time (cyan = left hand, orange = right hand). |

These toggles also control the **Skeleton** panel.

---

## Drawing Tools

Each camera tab has a toolbar at the top for annotating the video:

- **Tools:** Line, Circle, Freehand — click one to activate, click again to deselect.
- **Colors:** Red, Green, Blue, Yellow, White — pick a color for your strokes.
- **Undo / Clear** — Remove the last stroke or clear all annotations.
- **Trail / Clear Trail** — Toggle the club head trail overlay and clear accumulated trail data.

---

## Recording a Swing

### Manual Recording

1. Click **Recording Studio** in the toolbar to enter the dedicated recording layout.
2. Click **Start Recording** — the indicator turns red and the status shows "Recording..."
3. Swing.
4. Click **Stop Recording** — you're taken into review mode automatically.

### Auto-Trigger (with Nova)

When your Nova is connected and you're in Recording Studio:

1. The setup bar shows **AUTO ARMED** in green.
2. Hit a shot — the Nova sends a UDP trigger.
3. Recording starts automatically (with ~3 seconds of pre-roll already captured).
4. The status shows **AUTO-CAPTURE** in orange.
5. Recording stops after 1.5 seconds and enters review mode.

### What Gets Saved

Each recording session creates files in your data directory:

| File | Contents |
|------|----------|
| `swing_TIMESTAMP.csv` | Force plate data at 60 Hz |
| `swing_TIMESTAMP.mp4` | Camera video (or `_cam_0.mp4`, `_cam_1.mp4` for multi-camera) |
| `swing_TIMESTAMP_shots.json` | Nova launch monitor shot data |

---

## Reviewing a Swing

After recording, you enter review mode with transport controls at the bottom:

| Control | Action |
|---------|--------|
| **Play / Pause** | Play back the recording (also **Space** key) |
| **Step Forward** | Advance one frame (also **Right Arrow**) |
| **Step Backward** | Go back one frame (also **Left Arrow**) |
| **Slider** | Scrub to any point in the recording |
| **Speed** | Click to cycle: 0.25x, 0.50x, 0.75x, 1.0x |
| **Exit** | Leave review mode (also **Escape**) |

### Replaying a Saved Swing

Click **Swing Replay...** in the toolbar and select a CSV file. If a matching MP4 exists in the same folder, the video plays back in sync. Multi-camera recordings are detected automatically.

---

## Stance Calibration

1. Click **Calibrate Stance** in the toolbar.
2. Follow the on-screen instructions in the Details drawer (yellow text).
3. Stand on the board in the prompted positions.
4. Once complete, your stance width is displayed and used for CoP analysis.

---

## Details Drawer

Click **Details** in the toolbar to expand the left-side drawer showing:

- Total weight, phase, CoP speed
- L/R and F/B distribution bars
- Torque and compression readings
- Stance width (after calibration)
- Last Nova shot summary (if connected)

---

## Theme

Click the sun/moon icon at the right end of the toolbar to toggle between **Dark** and **Light** mode. Your choice is remembered across sessions.

---

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| **Space** | Play / Pause (review mode) |
| **Right Arrow** | Step forward one frame |
| **Left Arrow** | Step backward one frame |
| **Escape** | Exit review or recording studio |
