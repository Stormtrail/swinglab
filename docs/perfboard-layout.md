# Perfboard Layout — Shanktuary Force Plate

## Board Size

70mm x 50mm perfboard (27 columns x 19 rows at 2.54mm pitch).

Columns labeled A-AA (left to right), rows labeled 1-19 (top to bottom).

## Component Placement (Top View)

```
     A B C D E F G H I J K L M N O P Q R S T U V W X Y Z AA
     ┌─────────────────────────────────────────────────────────┐
  1  │ .   .   .   .   .   .   .   .   .   .   .   .   .   .  │
     │                                                         │
  2  │ . ┌─ESP32─(USB this end)──────────────────────────┐ .   │
  3  │ . │ 3V3  ○───────────────────────────────── GND   │ .   │
  4  │ . │ EN                                     G23    │ .   │
  5  │ . │ G36                                    G22    │ .   │
  6  │ . │ G39                                    TX0    │ .   │
  7  │ . │ G34                                    RX0    │ .   │
  8  │ . │ G35                                    G21    │ .   │
  9  │ . │ G32                                    G19    │ .   │
 10  │ . │ G33                                    G18    │ .   │
 11  │ . │ G25                                    G5     │ .   │
 12  │ . │ G26                                    G17    │ .   │
 13  │ . │ G27                                    G16    │ .   │
 14  │ . │ G14                                    G4     │ .   │
 15  │ . │ G12                                    G15    │ .   │
 16  │ . │ G13                                    G2     │ .   │
 17  │ . │ GND                                    G0     │ .   │
 18  │ . │ VIN                                    3V3    │ .   │
 19  │ . └───────────────────────────────────────────────┘ .   │
     └─────────────────────────────────────────────────────────┘

     USB port faces UP (row 2 edge) — accessible from plate edge
```

Note: The ESP32 sits on **female pin headers** so you can remove it. It spans
roughly columns C-Y, rows 2-19.

## ADS1256 Module Placement

The ADS1256 module mounts on the **back side** of the perfboard using a second
set of female headers, oriented so its analog input pins face the edge where
sensor wires come in.

If your ADS1256 module won't fit on the back, mount it alongside the ESP32.
Most 70x50mm boards are tight, so an **80x50mm or 70x60mm perfboard** gives
more room. Alternatively, stack the ADS1256 on a small daughter board connected
with short wires.

### Practical layout — ADS1256 on short fly wires

Since the ESP32 with its breakout/screw terminal board takes up most of a
70x50 perfboard, the cleanest approach is:

```
  ┌──────────────────────────────────────┐
  │  ┌──────────────────────────────┐    │
  │  │         ESP32                │    │  70mm x 50mm
  │  │      (on female headers)     │    │  perfboard
  │  │                              │    │
  │  └──────────────────────────────┘    │
  │                                      │
  │  [R1] [R2] [C1] [C2] [C5] [C6]     │  ← resistors & caps
  └──────────┬───────────────────────────┘
             │ short fly wires (3-5cm)
  ┌──────────┴───────────────────────────┐
  │        ADS1256 Module                │  mounted separately
  │     (on its own small board          │  with standoffs
  │      or directly to plate)           │  next to perfboard
  └──────────────────────────────────────┘
```

## Wiring Map

### Power Rails (solder on perfboard)

| From              | To                        | How                               |
|-------------------|---------------------------|-----------------------------------|
| ESP32 3V3 (row 3) | Power rail strip on board | Solder wire along row 1           |
| ESP32 GND (row 3) | Ground rail strip         | Solder wire along row 1           |
| 3V3 rail          | ADS1256 VCC               | Fly wire                          |
| GND rail          | ADS1256 GND               | Fly wire                          |
| 3V3 rail          | 10µF electrolytic (+)     | Solder on board, (-) to GND rail  |
| 3V3 rail          | 100nF cap (ADS power)     | Solder on board, other leg to GND |

### SPI Bus (fly wires from ESP32 to ADS1256)

| ESP32 Pin   | Row on board | ADS1256 Pin | Wire Color Suggestion |
|-------------|-------------|-------------|----------------------|
| GPIO 18     | Row 10 right | SCLK       | Yellow               |
| GPIO 23     | Row 4 right  | DIN (MOSI) | Green                |
| GPIO 19     | Row 9 right  | DOUT (MISO)| Blue                 |
| GPIO 5      | Row 11 right | CS         | Orange               |
| GPIO 4      | Row 14 right | DRDY       | White                |

### Voltage Divider (solder on perfboard)

```
  3V3 rail ──[R1: 10kΩ]──┬──[R2: 10kΩ]── GND rail
                          │
                          ├── Wire to ADS1256 AINCOM pin
                          │
                          ├── [C1: 100nF] ── GND rail
                          │
                     (this junction is ~1.65V)
```

Solder R1, R2, and C1 in the empty rows at the bottom of the perfboard
(rows 18-19 area, or wherever there's space around the ESP32).

### Load Cell Input Caps (solder on perfboard or near ADS1256)

These 100nF caps go between each ADS1256 analog input and GND.
Best to solder them as close to the ADS1256 as possible.

| Cap  | Between           | Purpose             |
|------|-------------------|---------------------|
| C2   | AIN0 — GND        | Sensor TL decoupling |
| C3   | AIN1 — GND        | Sensor TR decoupling |
| C4   | AIN2 — GND        | Sensor BL decoupling |
| C5   | AIN3 — GND        | Sensor BR decoupling |

If the ADS1256 is on its own small board, solder these caps directly next
to the ADS1256 module pins rather than running long wires back to the
perfboard.

### Load Cell Connections

| Sensor   | Yellow (E+) | Black (E-) | Red (Signal) |
|----------|-------------|------------|--------------|
| Top-Left | 3V3 rail    | GND rail   | ADS1256 AIN0 |
| Top-Right| 3V3 rail    | GND rail   | ADS1256 AIN1 |
| Bottom-Left | 3V3 rail | GND rail   | ADS1256 AIN2 |
| Bottom-Right| 3V3 rail | GND rail   | ADS1256 AIN3 |

**Tip**: Use JST-XH 3-pin connectors so you can disconnect sensors without
desoldering. Solder the JST socket to the board, crimp the sensor wires into
JST plugs.

## Recommended Connector Setup

```
  Sensor wires (from load cells under plate)
       │  │  │  │
       ▼  ▼  ▼  ▼
  ┌─[JST]─[JST]─[JST]─[JST]─┐    4x JST-XH 3-pin
  │                           │
  │   ADS1256 module          │    Small board or area
  │   + input caps C2-C5      │    near sensors
  │   + AINCOM divider        │
  │                           │
  └─────────┬─────────────────┘
            │  5 fly wires (SPI + DRDY)
            │  + 2 power wires (3V3, GND)
  ┌─────────┴─────────────────┐
  │                           │
  │   ESP32 on perfboard      │    Main board
  │   + bulk caps             │    mounted to plate frame
  │                           │
  └──────────┬────────────────┘
             │
           USB out ──→ to computer
```

## Mounting to the Force Plate

### Underslung (recommended)

```
  ════════════════════════  Top plate (stepping surface)
  [LC]                [LC]  Load cells at corners
  ════════════════════════  Bottom plate
      ║  M3 standoffs  ║
      ║    (10mm)       ║
  ┌───╨────────────────╨──┐
  │   ESP32 perfboard     │  Mounted underneath
  │   + ADS1256 nearby    │  USB port faces out one side
  └───────────────────────┘
```

- Drill 4x M3 holes in bottom plate to match perfboard mounting holes
- Use 10mm M3 standoffs + nuts
- Position so USB port is accessible from the plate edge
- Route sensor wires through small holes in the bottom plate, one near each
  corner where the load cells sit

### Hardware needed for mounting

- 4x M3 x 10mm standoffs (male-female)
- 4x M3 x 6mm screws
- 4x M3 nuts
- Drill bit: 3.2mm for M3 clearance holes

## Soldering Order

1. **Female pin headers** for ESP32 — solder these first, test fit the ESP32
2. **Power rail wires** — run 3V3 and GND traces along the board edge
3. **10µF bulk cap** — near the 3V3/GND connection point
4. **Voltage divider** (R1, R2, C1) — in available space
5. **SPI fly wires** — solder to the correct ESP32 header pins, leave
   other ends free to connect to ADS1256
6. **ADS1256 area** — either on the same board or a small daughter board:
   - Female headers for ADS1256 module
   - Input caps C2-C5
   - AINCOM wire from voltage divider
7. **JST connectors** or solder pads for load cell wires
8. **Test with serial monitor** before mounting to plate

## Pre-Flight Checklist

Before mounting permanently:

- [ ] Flash firmware: `pio run --target upload --upload-port /dev/ttyUSB0`
- [ ] Run monitor: `python -m wbb_golf.board.serial_monitor --port /dev/ttyUSB0 --raw`
- [ ] Verify ADS1256 init: STATUS=0x36, DRATE=0xA1
- [ ] Press each load cell individually, confirm correct channel responds
- [ ] Verify no shorts (check 3V3 to GND resistance before powering on)
- [ ] Tare with no load: all channels should read near 0
