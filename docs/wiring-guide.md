# Shanktuary Force Plate Wiring Guide

## Components

- 2x ESP32 Dev Module
- 2x ADS1256 (24-bit ADC, SPI)
- 8x Half-bridge load cells (50kg, 3-wire: Black/Yellow/Red)
- 2x HX711 (for beam cells, when available)
- 4x 10kΩ 1% metal film resistors (voltage dividers for AINCOM)
- ~24x 100nF ceramic disc capacitors (decoupling)
- 2x 10µF 63V electrolytic capacitors (power rail bulk decoupling)

## Load Cell Wire Colors

| Wire   | Function                          |
|--------|-----------------------------------|
| Red    | Common (signal midpoint)          |
| Black  | E- (one end of strain gauge)      |
| Yellow | E+ (other end of strain gauge)    |

## ESP32 → ADS1256 SPI Wiring

### ADS1256 #1 (Left Foot)

| ADS1256 Pin | ESP32 Pin  |
|-------------|------------|
| VCC         | 3.3V       |
| GND         | GND        |
| SCLK        | GPIO 18    |
| DIN (MOSI)  | GPIO 23    |
| DOUT (MISO) | GPIO 19    |
| CS          | GPIO 5     |
| DRDY        | GPIO 4     |
| PDWN        | 3.3V (or unconnected) |

### ADS1256 #2 (Right Foot) — Same SPI Bus, Different Control Pins

| ADS1256 Pin | ESP32 Pin  |
|-------------|------------|
| VCC         | 3.3V       |
| GND         | GND        |
| SCLK        | GPIO 18 (shared) |
| DIN (MOSI)  | GPIO 23 (shared) |
| DOUT (MISO) | GPIO 19 (shared) |
| CS          | GPIO 15    |
| DRDY        | GPIO 16    |
| PDWN        | 3.3V (or unconnected) |

## HX711 Beam Cells (When Available)

| HX711 #1 (Left Beam) | ESP32 Pin |
|-----------------------|-----------|
| DOUT                  | GPIO 25   |
| SCK                   | GPIO 26   |
| VCC                   | 3.3V      |
| GND                   | GND       |

| HX711 #2 (Right Beam) | ESP32 Pin |
|------------------------|-----------|
| DOUT                   | GPIO 27   |
| SCK                    | GPIO 14   |
| VCC                    | 3.3V      |
| GND                    | GND       |

## Load Cell → ADS1256 Wiring

Each foot uses 4 half-bridge load cells read as single-ended channels against AINCOM.

### Excitation (shared across all 4 sensors per foot)

```
All 4 Yellow wires ──→ 3.3V rail
All 4 Black wires  ──→ GND rail
```

### Signal (Red wire from each sensor to individual ADS1256 input)

| Sensor Position | Red Wire → | ADS1256 Channel |
|-----------------|------------|-----------------|
| Top-Left        | AIN0       | CH0             |
| Top-Right       | AIN1       | CH1             |
| Bottom-Left     | AIN2       | CH2             |
| Bottom-Right    | AIN3       | CH3             |

Same mapping for both feet (each foot has its own ADS1256).

### Input Decoupling (one per AIN channel)

```
Each AINx pin ──┬── 100nF ceramic cap ──→ GND
                |
                └── Red wire from sensor
```

### AINCOM Voltage Reference

Create a voltage divider to set AINCOM at 1.65V (half of 3.3V):

```
3.3V ──[10kΩ]──┬──[10kΩ]── GND
               |
               ├── AINCOM pin on ADS1256
               |
               └── 100nF ceramic cap ── GND
```

### ADS1256 Power Decoupling

```
3.3V ──┬── 100nF ceramic cap ── GND   (close to VCC pin)
       |
       └── 10µF electrolytic cap ── GND (bulk, on power rail)
```

## Full Breadboard Wiring Diagram

```
ESP32                          Breadboard Power Rails            ADS1256
─────                          ──────────────────────            ───────

3.3V ────────────┬──────────────── VCC
                 │
                 ├── 10µF electrolytic cap ── GND
                 ├── 100nF ceramic cap ── GND (close to ADS VCC pin)
                 │
                 ├──[10kΩ]──┬──[10kΩ]── GND      ← AINCOM voltage divider
                 │          ├── 100nF cap ── GND
                 │          └────────────────────── AINCOM
                 │
                 ├── All Yellow wires (4 sensors)
                 │
GND ─────────────┼──────────────── GND
                 │
                 └── All Black wires (4 sensors)

GPIO 18 (SCK) ──────────────────── SCLK
GPIO 23 (MOSI) ─────────────────── DIN
GPIO 19 (MISO) ─────────────────── DOUT
GPIO 5 ─────────────────────────── CS       (ADS #1)
GPIO 4 ─────────────────────────── DRDY     (ADS #1)
GPIO 15 ────────────────────────── CS       (ADS #2, if using two)
GPIO 16 ────────────────────────── DRDY     (ADS #2, if using two)


Sensor TL Red ──┬── 100nF cap ── GND
                └───────────────── AIN0

Sensor TR Red ──┬── 100nF cap ── GND
                └───────────────── AIN1

Sensor BL Red ──┬── 100nF cap ── GND
                └───────────────── AIN2

Sensor BR Red ──┬── 100nF cap ── GND
                └───────────────── AIN3
```

## Firmware Channel Mapping

The ESP32 firmware sends 47-byte binary frames with this channel order:

```
Index 0 = Left foot Top-Left       (ADS1256 #1, AIN0)
Index 1 = Left foot Top-Right      (ADS1256 #1, AIN1)
Index 2 = Left foot Bottom-Left    (ADS1256 #1, AIN2)
Index 3 = Left foot Bottom-Right   (ADS1256 #1, AIN3)
Index 4 = Right foot Top-Left      (ADS1256 #2, AIN0)
Index 5 = Right foot Top-Right     (ADS1256 #2, AIN1)
Index 6 = Right foot Bottom-Left   (ADS1256 #2, AIN2)
Index 7 = Right foot Bottom-Right  (ADS1256 #2, AIN3)
```

## Sensor Placement (Top View)

```
         ┌─────────────────────────────────┐
         │          FRONT (toes)           │
         │                                 │
         │   [TL]                   [TR]   │
         │                                 │
         │                                 │
         │                                 │
         │   [BL]                   [BR]   │
         │                                 │
         │          BACK (heel)            │
         └─────────────────────────────────┘
```

## Testing

Run the serial monitor to verify readings:

```bash
python -m wbb_golf.board.serial_monitor --port /dev/ttyUSB0 --raw
```

With no load, all channels should read ~0. Pressing on a sensor should produce a positive ADC count on its corresponding channel.

## Notes

- SPI clock is set to 1MHz (conservative for breadboard wiring)
- ADS1256 PGA gain is set to 64 (good for ~1mV/V load cell output at 3.3V excitation)
- ADS1256 data rate is 1000 SPS, scanning 8 channels gives ~125 Hz per channel
- Frame output rate is ~80 Hz over USB serial at 921600 baud
- Keep wires between load cells and ADS1256 short; twist S+/S- pairs if over 15cm
