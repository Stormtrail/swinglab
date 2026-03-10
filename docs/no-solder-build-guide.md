# Shanktuary Force Plate — No-Solder Build Guide

Complete assembly guide using breadboard, Wago connectors, and no soldering.

## Parts List

### Electronics (already have)
- 2x ESP32 Dev Module
- 2x ADS1256 module
- 8x Half-bridge load cells (50kg, 3-wire: Black/Yellow/Red)
- 2x Breadboard (one per foot)
- Jumper wires

### Electronics (ordered)
- 100nF ceramic disc capacitors (100-pack)
- 10kΩ 1% metal film resistors (120-pack)
- 10µF 63V electrolytic capacitors (15-pack)

### Connectors & Mounting
- Wago lever-lock connectors:
  - 4x 5-port (power distribution — Yellow and Black wires)
  - 8x 2-port (signal — Red wires to ADS1256 inputs)
- Hot glue gun + sticks (secures breadboard connections)
- Velcro command strips (mounts breadboard to plate)
- Zip ties (secures Wago connectors and cables)
- USB cables (one per ESP32)

### Plates & Surface
- 4x HDPE sheets 12" x 12" x 3/4" (2 top plates, 2 bottom plates)
- Golf hitting mat 5' x 3' x 5mm (cut into 12x12" pieces for top surface)
- Spray adhesive (attach turf to top plate)
- 16x M10 fender washers (load cell cups — 2 per cell, top and bottom)
- Epoxy (attach fender washers to plates)

---

## Step 1: Breadboard Layout

Each foot gets its own identical breadboard with an ESP32 and ADS1256.
Everything below is PER FOOT — build it twice.

### ESP32 Placement

Push the ESP32 into the breadboard with the USB port facing the edge
(so you can plug in the cable when it's mounted to the plate).

### ADS1256 Placement

Push the ADS1256 module into the breadboard next to the ESP32.
Make sure no pins are sharing rows with ESP32 pins unless intentionally
connected.

### SPI Wiring (jumper wires on breadboard)

| ESP32 Pin  | ADS1256 Pin | Jumper Wire Color |
|------------|-------------|-------------------|
| GPIO 18    | SCLK        | Yellow            |
| GPIO 23    | DIN (MOSI)  | Green             |
| GPIO 19    | DOUT (MISO) | Blue              |
| GPIO 5     | CS          | Orange            |
| GPIO 4     | DRDY        | White             |
| 3.3V       | VCC         | Red               |
| GND        | GND         | Black             |

### Power Rails

Run jumper wires from ESP32 to the breadboard power rails:

```
ESP32 3V3 pin ── jumper wire ──→ breadboard (+) rail (red stripe)
ESP32 GND pin ── jumper wire ──→ breadboard (-) rail (blue stripe)
```

---

## Step 2: Voltage Divider (AINCOM Reference)

This creates a stable 1.65V reference for the ADS1256 analog inputs.
All components push directly into the breadboard.

### What to build

```
(+) rail                                              (-) rail
 3.3V ───[10kΩ resistor]───┬───[10kΩ resistor]─────── GND
                            │
                            ├── jumper wire to ADS1256 AINCOM pin
                            │
                            └── 100nF ceramic cap ──── (-) rail (GND)
```

### How to build it on the breadboard

1. Pick an empty row, call it row A
2. Push one leg of the first 10kΩ resistor into the (+) rail, other leg into row A
3. Push one leg of the second 10kΩ resistor into row A, other leg into the (-) rail
4. Push one leg of a 100nF cap into row A, other leg into the (-) rail
5. Run a jumper wire from row A to the ADS1256 AINCOM pin

The junction at row A is now at 1.65V — exactly half of 3.3V.

---

## Step 3: Decoupling Capacitors

All caps push directly into the breadboard. Short legs into the nearest
GND rail connection.

### Power decoupling (on the 3.3V rail)

| Component         | (+) leg / side     | (-) leg / side    | Purpose              |
|-------------------|--------------------|-------------------|----------------------|
| 10µF electrolytic | (+) rail (3.3V)    | (-) rail (GND)    | Bulk power filtering |
| 100nF ceramic     | (+) rail (3.3V)    | (-) rail (GND)    | ADS1256 power noise  |

**Important**: The 10µF electrolytic is polarized!
- Longer leg = positive → goes to 3.3V rail
- Shorter leg (with stripe on body) = negative → goes to GND rail

The 100nF ceramic caps are NOT polarized — either leg in either hole.

### Input decoupling (one per ADS1256 analog input)

| Cap  | One leg into         | Other leg into | Purpose                |
|------|----------------------|----------------|------------------------|
| C1   | Same row as AIN0     | (-) rail (GND) | Sensor TL noise filter |
| C2   | Same row as AIN1     | (-) rail (GND) | Sensor TR noise filter |
| C3   | Same row as AIN2     | (-) rail (GND) | Sensor BL noise filter |
| C4   | Same row as AIN3     | (-) rail (GND) | Sensor BR noise filter |

"Same row as AINx" means the breadboard row where the ADS1256 AIN pin sits.
The cap connects that row directly to ground.

### Complete breadboard picture

```
  (+) 3.3V rail ═══════════════════════════════════════ (-) GND rail

  10µF:   (+)leg ──────────────────────────── (-)leg
  100nF:  leg ─────────────────────────────── leg        (ADS power)

  10kΩ:   ──────────┐
                     ├── row A (1.65V junction)
  10kΩ:   ──────────┘     │
  100nF:                   └───── leg ─────── (-) rail   (AINCOM cap)
                     │
                     └── jumper to AINCOM

  AIN0 row: ── 100nF cap ────────────────── (-) rail     (sensor TL)
  AIN1 row: ── 100nF cap ────────────────── (-) rail     (sensor TR)
  AIN2 row: ── 100nF cap ────────────────── (-) rail     (sensor BL)
  AIN3 row: ── 100nF cap ────────────────── (-) rail     (sensor BR)

  ┌────────────────────┐    ┌───────────────┐
  │      ESP32         │    │   ADS1256     │
  │   (on breadboard)  │    │ (on breadboard)│
  └────────────────────┘    └───────────────┘

  SPI jumper wires connecting them (see Step 2 table)
```

---

## Step 4: Load Cell Wiring with Wago Connectors

Each load cell has 3 wires: Yellow (E+), Black (E-), Red (Signal).

### Yellow wires (excitation positive) — all share 3.3V

Use one 5-port Wago connector:

```
  [WAGO 5-port]
    Port 1: jumper wire FROM breadboard 3.3V rail
    Port 2: Yellow wire from sensor TL
    Port 3: Yellow wire from sensor TR
    Port 4: Yellow wire from sensor BL
    Port 5: Yellow wire from sensor BR
```

### Black wires (excitation negative) — all share GND

Use one 5-port Wago connector:

```
  [WAGO 5-port]
    Port 1: jumper wire FROM breadboard GND rail
    Port 2: Black wire from sensor TL
    Port 3: Black wire from sensor TR
    Port 4: Black wire from sensor BL
    Port 5: Black wire from sensor BR
```

### Red wires (signal) — each goes to its own ADS1256 input

Use four 2-port Wago connectors:

```
  [WAGO 2-port] ── Red wire sensor TL ←→ jumper wire to AIN0 row on breadboard
  [WAGO 2-port] ── Red wire sensor TR ←→ jumper wire to AIN1 row on breadboard
  [WAGO 2-port] ── Red wire sensor BL ←→ jumper wire to AIN2 row on breadboard
  [WAGO 2-port] ── Red wire sensor BR ←→ jumper wire to AIN3 row on breadboard
```

### Wago connector usage

1. Flip the orange lever UP (open)
2. Strip ~10mm of insulation from the wire end
3. Push the bare wire into the hole
4. Push the lever DOWN (locked)
5. Tug gently to confirm it's secure

---

## Step 5: Securing Everything (Vibration Proofing)

Golf swings generate a lot of force. Breadboard connections can pop loose.

### Hot glue every breadboard connection

1. Plug in all wires and verify everything works (run the serial monitor)
2. Heat up the hot glue gun
3. Put a small dab of hot glue where each wire enters the breadboard
4. Don't flood it — just enough to hold the wire in place
5. Let it cool before moving anything

Hot glue peels off cleanly if you ever need to rewire.

### Secure the Wago connectors

- Zip tie the Wago connectors together in a bundle
- Velcro or zip tie the bundle to the breadboard or plate

---

## Step 6: Plate Assembly

### Load cell mounting

1. Mark the 4 corners of each HDPE plate (about 25mm in from each edge)
2. Epoxy a fender washer at each corner on the TOP surface of the bottom plate
3. Epoxy a fender washer at each corner on the BOTTOM surface of the top plate
4. Let epoxy cure (24 hours)

```
  Side view of one corner:

  ══════════════  Top plate (HDPE)
  [fender washer]  ← epoxied to bottom of top plate
  ── load cell ──
  [fender washer]  ← epoxied to top of bottom plate
  ══════════════  Bottom plate (HDPE)
```

The fender washers keep the load cells centered and spread the contact area.

### Electronics mounting

Mount the breadboard + Wagos to the underside of the bottom plate:

```
  ══════════════════════════════  Top plate + turf
  [LC]            [LC]
  [LC]            [LC]
  ══════════════════════════════  Bottom plate
       ║  velcro strips   ║
  ┌────╨──────────────────╨───┐
  │  Breadboard               │  Velcro command strips
  │  + Wago bundle            │  hold it to the plate
  │  + USB cable out the side │
  └───────────────────────────┘
```

1. Stick velcro command strips to the back of the breadboard
2. Stick the other side to the underside of the bottom plate (center)
3. Zip tie the Wago bundle next to the breadboard
4. Route sensor wires from each corner through/around the plate edge
   to the Wagos

### Turf surface

1. Cut the golf mat into 12" x 12" squares (one per top plate)
2. Spray adhesive on the top surface of each top plate
3. Press the turf square down firmly
4. Let it set for an hour before stepping on it

---

## Step 7: Wire Routing

Route sensor wires along the underside of the bottom plate to keep
things tidy.

```
  Bottom plate (viewed from underneath):

  ┌──────────────────────────────────┐
  │ (TL)wire──────┐                  │
  │               │   ┌──────(TR)wire│
  │               ▼   ▼              │
  │         [Breadboard]             │
  │         [+ ESP32   ]             │
  │         [+ ADS1256 ]             │
  │         [+ Wagos   ]             │
  │               ▲   ▲              │
  │ (BL)wire──────┘   └──────(BR)wire│
  │                                  │
  │           USB cable ────────→ out│
  └──────────────────────────────────┘
```

- Use small adhesive cable clips to route wires flat against the plate
- Or just zip tie them loosely along the edges
- Keep wires as short as practical (less noise)

---

## Step 8: Testing

### Before mounting to plates

1. Plug in USB cable
2. Open terminal:
   ```
   sudo chmod 666 /dev/ttyUSB0
   python -m wbb_golf.board.serial_monitor --port /dev/ttyUSB0 --raw
   ```
3. Verify init: STATUS=0x36, DRATE=0xA1
4. All channels should read ~0 with no load
5. Press each sensor individually — only its channel should respond
6. Verify correct channel mapping (TL sensor moves L-TL reading, etc.)

### After mounting to plates

1. Stand on the plate with both feet
2. Run the serial monitor
3. All 4 channels should show positive values
4. Shift weight to each corner — corresponding channel should increase
5. Total should roughly equal your body weight (after calibration)

---

## Wago Connector Shopping List (Per Foot)

| Type        | Quantity | Purpose                              |
|-------------|----------|--------------------------------------|
| 5-port Wago | 2        | All Yellows + 3.3V, All Blacks + GND |
| 2-port Wago | 4        | Each Red signal wire to ADS input     |

**Total for both feet: 4x 5-port, 8x 2-port Wago connectors**

---

## Complete Parts Summary

| Item                           | Qty   | Purpose                    |
|--------------------------------|-------|----------------------------|
| ESP32 Dev Module               | 2     | Microcontroller per foot   |
| ADS1256 module                 | 2     | ADC per foot               |
| Half-bridge load cells (50kg)  | 8     | 4 per foot                 |
| Breadboard                     | 2     | One per foot               |
| Jumper wires                   | ~30   | Breadboard connections     |
| 10kΩ 1% resistors             | 4     | Voltage dividers (2/foot)  |
| 100nF ceramic caps             | 14    | Decoupling (7 per foot)    |
| 10µF electrolytic caps         | 2     | Bulk power (1 per foot)    |
| 5-port Wago connectors         | 4     | Power distribution         |
| 2-port Wago connectors         | 8     | Signal connections         |
| HDPE 12x12x3/4"               | 4     | 2 top + 2 bottom plates   |
| M10 fender washers             | 16    | Load cell cups             |
| Epoxy                          | 1     | Attach washers to plates   |
| Golf mat (5x3 ft, 5mm)        | 1     | Top surface (cut to fit)   |
| Spray adhesive                 | 1     | Attach turf to top plate   |
| Hot glue gun + sticks          | 1     | Secure breadboard wires    |
| Velcro command strips          | 1 pkg | Mount breadboard to plate  |
| Zip ties                       | 1 pkg | Cable management           |
| USB cables                     | 2     | One per ESP32              |

---

## Troubleshooting

### Channel reads -1 or 0xFFFFFF
- ADS1256 not communicating — check SPI jumper wires
- Make sure CS and DRDY jumpers are on the correct GPIO pins

### All channels read 0
- Normal with no load cells connected
- If load cells are connected: check Yellow/Black excitation wires in Wagos
- Make sure AINCOM voltage divider is built (should read ~1.65V with multimeter)

### One channel stuck at 0
- Check that specific sensor's Red wire Wago connection
- Check the 100nF cap on that AIN input

### Noisy readings (values jumping around)
- Add/check the 100nF decoupling caps on each AIN input
- Keep sensor wires short
- Make sure 10µF bulk cap is on the power rail
- Check that electrolytic cap polarity is correct (+ to 3.3V)

### Breadboard wires popping out
- Hot glue each connection point
- Make sure wires are fully seated in the breadboard holes

### Readings drift over time
- Normal for load cells — use the tare function:
  ```
  python -m wbb_golf.board.serial_monitor --port /dev/ttyUSB0 --tare
  ```
- Temperature changes cause drift — let the system warm up for 5 minutes
