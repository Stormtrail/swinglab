# Sensor Research — Force Plate & Pressure Mat Alternatives

## Current Setup
- Wii Balance Board: 4 strain gauge load cells, ~60 Hz, single plate
- Measures: Fz (vertical force), CoP (x, y), diagonal torque estimate

---

## Option 1: DIY Load Cell Force Plate (Vertical Only)

### Parts
- 4x 50kg strain gauge load cells (~$4 each) — e.g. [Adafruit 4543](https://www.adafruit.com/product/4543)
- 4x HX711 load cell amplifiers (~$2 each) — e.g. [SparkFun SEN-13879](https://www.sparkfun.com/products/13879)
- 1x ESP32 or Arduino Mega
- Rigid platform (aluminum/plywood)

### What You Get (3 DOF per plate)
| DOF | Derivation |
|-----|-----------|
| Fz (vertical force) | F1 + F2 + F3 + F4 |
| CoP_x (medial-lateral) | sum(Fi * xi) / Fz |
| CoP_y (anterior-posterior) | sum(Fi * yi) / Fz |

### Two Separate Plates (8 cells total, ~$80-100)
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
- HX711 runs at 10 Hz or 80 Hz. Use 80 Hz mode. NAU7802 does up to 320 Hz over I2C.
- 4x 50kg = 200kg max. Golf swings generate 1.5-2x bodyweight peak forces.
  Use 4x 50kg per foot (200kg per foot) for safety margin.
- HX711 outputs raw counts — need tare/calibration step.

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

- **Load cells**: New `SerialBackend` returning 4 corner values per plate → existing pipeline works as-is
- **6-axis sensors**: Expand `SensorReading` to include Fx/Fy/Mz channels → add new processing modules
- **Pressure mat**: New `MatrixBackend` returning 2D array → new `MatrixCoPCalculator`, direct heat map feed

The downstream pipeline (CoP → swing detection → velocity → compression → torque → UI) stays the same regardless of sensor choice. Only the input layer changes.
