# Sensor Research — Force Plate & Pressure Mat Alternatives

## Current Setup
- Wii Balance Board: 4 strain gauge load cells, ~60 Hz, single plate
- Measures: Fz (vertical force), CoP (x, y), diagonal torque estimate

---

## Option 1: DIY Load Cell Force Plate (Vertical Only)

### Load Cells

| Cell | Capacity | Use Case | Price (each) | Notes |
|------|----------|----------|-------------|-------|
| Bar strain gauge (50kg) | 200kg per plate (4x) | Budget build, lighter golfers | ~$5 | [Adafruit 4543](https://www.adafruit.com/product/4543) |
| **Bar strain gauge (200kg)** | **800kg per plate (4x)** | **Recommended — handles golf impact forces (1.5-2x BW)** | **~$8** | Search "200kg load cell bar" on Amazon |
| Single-point platform cell (200kg) | 200kg per plate (1x) | Simpler build, but NO per-foot CoP/heat map | ~$10-15 | [Amazon 200kg cantilever](https://www.amazon.com/Electronic-Platform-Pressure-Balanced-Cantilever/dp/B0CXXT26K2) — off-center load compensation built in |
| Phidgets FRC4142 (150kg matched set of 4) | 150kg per plate | Pre-matched, wire in parallel, higher quality | ~$30-40/set | [Phidgets FRC4142](https://www.phidgets.com/?prodid=1302) — best if budget allows |

**Recommendation: 8x 200kg bar cells** — keeps 4-corner data for CoP and heat map per foot, handles peak golf forces safely.

### ADC / Amplifier

| ADC | Sample Rate | Resolution | Channels | Interface | Price | Notes |
|-----|-------------|-----------|----------|-----------|-------|-------|
| HX711 | 10 or 80 Hz | 24-bit | 1 per board | GPIO (2-wire) | ~$2 | Baseline. Need 8 boards. [SparkFun SEN-13879](https://www.sparkfun.com/products/13879) |
| NAU7802 (SparkFun Qwiic) | 10-320 Hz | 24-bit, 23 ENOB | 1 per board | I2C (Qwiic) | ~$10 | Better noise, daisy-chainable, no soldering. [SparkFun NAU7802](https://www.sparkfun.com/sparkfun-qwiic-scale-nau7802.html) |
| **ADS1256** | **Up to 30k SPS** | **24-bit, PGA 1-64x** | **8 differential on one board** | **SPI** | **~$15** | **Best value — one board reads all 8 cells. 3,750 Hz/channel even scanning all 8.** [Amazon ADS1256](https://www.amazon.com/HiLetgo-ADS1256-Acquisition-Precision-Collecting/dp/B09KGXC44Q), [TI Datasheet](https://www.ti.com/product/ADS1256) |

**Recommendation: ADS1256** — one $15 board replaces 8x HX711 ($16) or 8x NAU7802 ($80), with better specs, built-in PGA, and one SPI bus to the ESP32.

### Microcontroller
- 1x ESP32 DevKit (~$8) — SPI for ADS1256, WiFi/USB serial to PC

### Other Parts
- 2x rigid platform (plywood or aluminum, ~30x25cm per foot) (~$15)
- Wiring, connectors, protoboard (~$10)

### Recommended BOM

| Component | Qty | Cost |
|-----------|-----|------|
| 200kg bar load cells | 8 | ~$64 |
| ADS1256 24-bit 8-ch ADC module | 1 | ~$15 |
| ESP32 DevKit | 1 | ~$8 |
| Rigid platforms (plywood/aluminum) | 2 | ~$15 |
| Wiring, connectors, protoboard | — | ~$10 |
| **Total** | | **~$112** |

### Budget BOM (50kg cells, still fine for golfers under ~90kg / 200lbs)

| Component | Qty | Cost |
|-----------|-----|------|
| 50kg bar load cells | 8 | ~$40 |
| ADS1256 24-bit 8-ch ADC module | 1 | ~$15 |
| ESP32 DevKit | 1 | ~$8 |
| Rigid platforms | 2 | ~$15 |
| Wiring, connectors, protoboard | — | ~$10 |
| **Total** | | **~$88** |

### What You Get (3 DOF per plate, bar cells only)
| DOF | Derivation |
|-----|-----------|
| Fz (vertical force) | F1 + F2 + F3 + F4 |
| CoP_x (medial-lateral) | sum(Fi * xi) / Fz |
| CoP_y (anterior-posterior) | sum(Fi * yi) / Fz |

### Two Separate Plates (8 cells total)
With one plate per foot you get 6 independent channels:

**Can measure:**
- Lead/Trail Foot Pressure (CoP per foot) — exact
- Combined COP — exact
- Lead/Trail Vertical Force — exact
- Combined Vertical Forces — exact
- Stance Width — exact (with calibration)
- Centre of Mass location — approximate (CoP tracks CoM in quasi-static phases)
- Horizontal Plane / Vertical Torque — decent (Fz_lead - Fz_trail) * stance_width / 2
- Frontal Plane Torque — rough estimate from CoP shifts
- Free Moment per foot — very rough (diagonal asymmetry)

**Cannot measure (need shear sensors):**
- Medial/Lateral Force (Fx) — horizontal force
- Anterior/Posterior Force (Fy) — horizontal force
- Sagittal Plane Torque — requires Fy
- Transverse Plane Torque — requires Fx and Fy
- True Pivoting Torque (Mz) — requires shear measurement

### Notes
- With ADS1256: scanning 8 channels at 30k SPS total = ~3,750 Hz per channel. Even at conservative settings (1k SPS) you get 125 Hz per channel — more than enough.
- ADS1256 built-in PGA (1-64x gain) amplifies load cell millivolt signals directly — no external amplifier needed.
- 4x 50kg = 200kg max per plate from bar cells. Golf impact forces hit 1.5-2x bodyweight — tight for heavier golfers, but the beam cell handles the accurate force measurement.
- Still need tare/calibration step on startup (zero offset + known weight).

---

## Option 1B: Hybrid Design (Recommended)

Combine **single-point beam cells** (accurate total force) with **half-bridge bar cells** (spatial CoP data) on each plate. Best of both worlds.

### Physical Layout (per foot, x2)

```
┌─────────────────────────────┐
│  [bar cell]       [bar cell]│   ← 4x half-bridge bar cells (50kg each)
│                             │      mounted at corners of top plate
│       ┌───────────────┐     │      → CoP, heat map, diagonal torque
│       │  single-point │     │
│       │  beam cell    │     │   ← 1x single-point beam cell (200kg)
│       │  (underneath) │     │      mounted between base and top plate
│       └───────────────┘     │      → accurate total Fz per foot
│                             │
│  [bar cell]       [bar cell]│
└─────────────────────────────┘
```

### What Each Sensor Type Provides

| Measurement | Source | Quality |
|---|---|---|
| Per-foot total force (Fz) | Beam cell (200kg) | Excellent (0.2% accuracy, factory calibrated) |
| Per-foot CoP (toe/heel/medial/lateral) | 4x bar cells | Good |
| Per-foot heat map | 4x bar cells | Good (4-point interpolated) |
| Diagonal torque per foot | 4x bar cells | Good |
| Combined CoP | Both (beam for weight, bars for position) | Excellent |
| Cross-validation | Sum of 4 bars ≈ beam reading | Built-in sanity check |

### Why Hybrid > Either Alone

- **Beam cell** gives trustworthy force — bar cells in DIY assembly can have accuracy issues from uneven mounting
- **Bar cells** give spatial data (CoP, heat map) that a single beam cell can't
- **Cross-validation**: sum of 4 bar cells should roughly equal beam cell reading — if they diverge, you know something's off

### Channel Mapping

Bar cells must be read **individually** (not wired into a bridge) to get per-corner data for CoP.

| Component | ADC | Channels |
|---|---|---|
| 8x bar cells (4 per foot, individual) | ADS1256 (SPI, fast) | 8 ch |
| 2x beam cells (1 per foot) | 2x HX711 (GPIO, slow is fine) | 2 ch |

ADS1256 handles the bar cells at high speed for real-time CoP tracking.
HX711s handle beam cells — they only need accurate Fz at ~80 Hz.

### Hybrid BOM

| Component | Qty | Cost | Link |
|-----------|-----|------|------|
| 50kg half-bridge bar cells (4-pack kit) | 2 packs (8 cells) | ~$16-20 | [DIYmalls kit](https://www.amazon.com/DIYmalls-Weight-Amplifier-Weighing-Arduino/dp/B0DQDGV2QK), [Geekstory 4-pack](https://www.amazon.com/Half-bridge-Weighting-Sensor-Amplifier-Geekstory/dp/B079FTXR7Y) |
| 200kg single-point beam cells | 2 | ~$20-24 | [Amazon cantilever](https://www.amazon.com/Rectangle-Parallel-Cantilever-Compression-Platforms/dp/B0DFXPN2TN) |
| ADS1256 24-bit 8-ch ADC (for bar cells) | 1 | ~$15 | [Amazon ADS1256](https://www.amazon.com/HiLetgo-ADS1256-Acquisition-Precision-Collecting/dp/B09KGXC44Q) |
| HX711 amplifier (for beam cells) | 2 | ~$4 | Included in bar cell kits, or [SparkFun SEN-13879](https://www.sparkfun.com/products/13879) |
| ESP32 DevKit | 1 | ~$8 | — |
| Rigid platforms (plywood/aluminum, ~30x25cm) | 2 | ~$15 | — |
| Wiring, connectors, protoboard | — | ~$10 | — |
| **Total** | | **~$88-96** | |

### ESP32 Wiring Summary

```
ESP32
 ├── SPI ──→ ADS1256 (8 bar cell channels)
 │            CH0-3: left foot bar cells (TL, TR, BL, BR)
 │            CH4-7: right foot bar cells (TL, TR, BL, BR)
 ├── GPIO ──→ HX711 #1 (left foot beam cell)
 ├── GPIO ──→ HX711 #2 (right foot beam cell)
 └── USB ──→ PC (serial frames to SerialBackend)
```

---

## Option 2: 6-Axis Force/Torque Sensors (Full 3D Forces)

### What GASP / Swing Catalyst Use
Two 6-DOF force plates (one per foot), each measuring:
- Fz (vertical), Fx (medial-lateral), Fy (anterior-posterior)
- Mx (sagittal torque), My (frontal torque), Mz (free moment/pivoting)

This gives ALL ~20 GASP metrics directly.

### Commercial Prices (per sensor)
| Tier | Examples | Price |
|------|----------|-------|
| Industrial | ATI Gamma, Kistler, FUTEK | $4,000-$15,000 |
| Robotics | Robotous RFT64, OnRobot HEX | $2,500-$3,800 |
| Budget commercial | UFACTORY, Robotous RFT40 | $1,000-$2,500 |
| Alibaba OEM | Kunwei, DECENT | $300-$800 real quote ($100 listed is bait) |

**Verdict: Nothing under $100/sensor exists commercially.**

### Open Source DIY 6-Axis Options

1. **CoinFT** — Capacitive, <$10/unit, open source
   - Paper: https://arxiv.org/html/2503.19225v1
   - Project: https://hojung-choi.github.io/coinft.github.io/
   - Two PCBs + silicone rubber pillars, 12 electrodes, 360 Hz, USB serial
   - Problem: 0-10N range (need ~1000N+ for golf). Would need major scaling.
   - Interesting for: hybrid approach (shear-only measurement alongside load cells)

2. **TAMS 3D-Printed F/T Sensor** — ~$20/unit
   - GitHub: https://github.com/TAMS-Group/tams_printed_ft
   - 3D printed flexure body + 6 strain gauges + Arduino
   - Most practical for human-scale forces
   - ROS drivers, CAD, firmware all public

3. **Fiducial-based F/T Sensor** — ~$15/unit
   - GitHub: https://github.com/pvnkmrksk/fiducialforcesensor
   - Webcam watches printed markers on deformable body
   - Slow (camera framerate limited), rough accuracy

4. **MEMS Barometer-based F/T Sensor** — ~$30/unit
   - Paper: https://www.researchgate.net/publication/313018356
   - BMP280 barometers in sealed air chambers
   - Surprisingly robust and simple

### Hybrid Approach (Best Value)
- Load cells for Fz/CoP (cheap, proven, reliable)
- CoinFT-style or TAMS sensors for shear (Fx, Fy) only
- Shear forces during golf are ~20-30% of vertical, so lower range is OK
- Gets ~80% of GASP metrics for ~$100-150 total

---

## Option 3: Pressure Sensing Mat (Uneekor Balance Optix Style)

### What Uneekor Does
- 1,100+ pressure sensors in a grid under turf
- Resistive pressure matrix (rows × columns of conductive strips + piezoresistive film)
- Full-foot heat map, pressure distribution, CoP path
- Price: ~$3,000 (requires Swing Optix cameras)
- Product: https://uneekor.com/golf-launch-monitors/add-ons/performance-optix

### How It Works
```
Top layer:    ═══  ═══  ═══  ═══   (horizontal copper strips)
Middle:       [ Velostat / piezoresistive film ]
Bottom layer: ║   ║   ║   ║        (vertical copper strips)

Each intersection = 1 pressure sensing point
32 rows x 34 cols = 1,088 points ≈ "1,100+ sensors"
Scanned via multiplexers, ~90 Hz full scan rate
```

### DIY Build — BOM (~$100-130)
| Component | Cost |
|-----------|------|
| Velostat sheet (piezoresistive film) | $15 |
| Copper tape (1cm wide, self-adhesive) | $15 |
| 4x CD74HC4067 (16-ch analog mux) for columns | $8 |
| 4x 74HC595 shift registers for row scanning | $4 |
| ESP32 or Teensy 4.0 (fast ADC, USB) | $15-25 |
| ADS1115 16-bit ADC (optional, better resolution) | $5-10 |
| Rigid base (thin plywood/acrylic, ~60x30cm) | $15 |
| Indoor putting green turf topper | $15-25 |
| Wiring, protoboard, connectors | $10 |

### Resolution Options
| Resolution | Grid per foot | Total sensors | What you get |
|-----------|--------------|--------------|-------------|
| Low (WBB equivalent) | 2x2 | 8 | CoP + force, no heat map |
| Medium (recommended start) | 8x8 | 128 | Decent heat map, pressure zones |
| High (Uneekor-like) | 16x16 | 512 | Full pressure distribution |
| Overkill | 32x34 whole mat | 1,088 | Marketing number |

### Challenges
1. **Calibration** — Velostat is nonlinear. Each cell needs calibration or global curve fit.
2. **Crosstalk** — Pressing one cell bleeds into adjacent rows/columns. Fix with diodes or software.
3. **Durability** — Velostat drifts over time/temperature. Commercial mats use better films.
4. **Flatness** — Air gaps or uneven adhesion = dead spots.

### Tutorials
- Sensitronics FSR Matrix: https://www.sensitronics.com/tutorials/fsr-matrix-array/
- Instructables Pressure Matrix: https://www.instructables.com/Pressure-Sensor-Matrix/
- Velostat Mat Guide: https://www.instructables.com/Velostat-Homemade-Pressure-Sensor-Mat/
- Hi-Res Body Mat (Hackaday): https://hackaday.com/2017/10/29/hi-res-body-sized-pressure-sensor-mat/

---

## Software Integration

All options feed into the existing `BoardBackend` abstraction:

- **Load cells (Option 1 / 1B hybrid)**: New `SerialBackend` reads 10 channels from ESP32 over USB serial.
  - ESP32 firmware: read ADS1256 (8 bar cells) via SPI + 2x HX711 (beam cells) via GPIO, pack into a binary frame, send over USB serial at 80+ Hz.
  - `SerialBackend` parses frames into two `SensorReading` objects (one per plate, 4 bar cell corners each) plus two beam cell Fz values.
  - Existing `CoPCalculator` works per-plate as-is. Add a `DualPlateCoPCalculator` wrapper that computes per-foot CoP + combined CoP.
  - Beam cell Fz used as ground truth for total force; bar cell ratios used for CoP position.
  - Cross-validation: if abs(sum_bars - beam_fz) > threshold, flag calibration warning.
  - Downstream pipeline (swing detection → velocity → compression → torque → UI) unchanged.
- **6-axis sensors**: Expand `SensorReading` to include Fx/Fy/Mz channels → add new processing modules
- **Pressure mat**: New `MatrixBackend` returning 2D array → new `MatrixCoPCalculator`, direct heat map feed

The downstream pipeline (CoP → swing detection → velocity → compression → torque → UI) stays the same regardless of sensor choice. Only the input layer changes.

### ESP32 ↔ PC Serial Protocol (Option 1B Hybrid)

```
Frame format (binary, little-endian):
  0xAA 0x55          — sync header (2 bytes)
  uint32 timestamp_us — microseconds since boot (4 bytes)
  int32  ch0..ch7    — 8 bar cell ADC counts from ADS1256 (32 bytes)
                        ch0-3: left foot (TL, TR, BL, BR)
                        ch4-7: right foot (TL, TR, BL, BR)
  int32  beam0       — left foot beam cell from HX711 #1 (4 bytes)
  int32  beam1       — right foot beam cell from HX711 #2 (4 bytes)
  uint8  checksum    — XOR of all preceding bytes (1 byte)
  Total: 47 bytes per frame @ 80 Hz = 3,760 bytes/sec
```
