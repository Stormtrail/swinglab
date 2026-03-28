# SwingLab Quickstart

**New here? Start with the simulator — no hardware needed.**

---

## Try It in 60 Seconds (No Hardware)

**1. Install dependencies:**
```bash
pip install -r requirements.txt
```

**2. Launch in simulator mode:**
```bash
python run.py --simulate
```

The app opens with synthetic force data — you can explore every panel, record a
swing, and review playback without any hardware connected.

---

## First Swing Walkthrough

Once the app is open (simulator or real hardware):

1. **Calibrate** — Click **Calibrate Stance** in the toolbar and follow the on-screen instructions.
2. **Record** — Click **Recording Studio**, then **Start Recording**. Take your swing, then click **Stop Recording**.
3. **Review** — Review mode opens automatically. Use Space to play, arrow keys to step frame-by-frame, or drag the slider to scrub.

That's it. Those three steps are the core loop.

---

## Connect Real Hardware

### Wii Balance Board (Windows)

1. Press the red sync button on the underside of the board.
2. Open **Settings** (gear icon in the toolbar), then click **Pair Board** and follow the Bluetooth pairing dialog.
3. Click **Connect Board** — the status bar turns green when live.

### Custom Force Plate (USB)

1. Flash the ESP32 firmware: see [docs/no-solder-build-guide.md](docs/no-solder-build-guide.md) for build instructions and flashing steps.
2. Plug the board into USB.
3. Open **Settings** and click **Connect Board** — the app auto-detects the serial port.

### Wiring reference

See [docs/wiring-guide.md](docs/wiring-guide.md) for full load cell and ADS1256 wiring diagrams.

---

## Full Documentation

| Doc | Contents |
|-----|----------|
| [INSTRUCTIONS.md](INSTRUCTIONS.md) | Complete user guide — all panels, shortcuts, calibration, review |
| [docs/no-solder-build-guide.md](docs/no-solder-build-guide.md) | Hardware build — ESP32, ADS1256, load cells |
| [docs/wiring-guide.md](docs/wiring-guide.md) | Wiring diagrams and pinouts |
