"""CLI diagnostic tool for the ESP32 force plate serial connection.

Usage:
    python -m wbb_golf.board.serial_monitor [--port /dev/ttyUSB0] [--raw] [--tare]

Displays live force plate data in the terminal:
    - Per-channel raw ADC counts or calibrated kg values
    - Combined left/right foot totals
    - Frame rate and checksum error stats
"""

import argparse
import struct
import sys
import time

import serial
import serial.tools.list_ports

from .serial_backend import (
    FRAME_SIZE,
    PAYLOAD_FMT,
    PAYLOAD_SIZE,
    SYNC,
    CalibrationData,
    find_esp32_port,
)

HEADER_SIZE = 2


def parse_frame(frame: bytes) -> tuple | None:
    """Parse a 47-byte frame. Returns (device_ts, bar_raw[8], beam_raw[2]) or None."""
    if len(frame) != FRAME_SIZE:
        return None
    chk = 0
    for b in frame[:-1]:
        chk ^= b
    if chk != frame[-1]:
        return None
    values = struct.unpack(PAYLOAD_FMT, frame[HEADER_SIZE:HEADER_SIZE + PAYLOAD_SIZE])
    return values[0], list(values[1:9]), [values[9], values[10]]


def collect_tare(ser: serial.Serial, num_samples: int = 100) -> list[int]:
    """Collect samples and return average raw value per bar channel."""
    print(f"Taring... collecting {num_samples} samples (keep plates empty)")
    sums = [0] * 8
    count = 0
    buf = bytearray()

    while count < num_samples:
        avail = ser.in_waiting
        if avail > 0:
            buf.extend(ser.read(avail))

        while len(buf) >= FRAME_SIZE:
            idx = buf.find(SYNC)
            if idx < 0:
                buf = buf[-1:]
                break
            if idx > 0:
                buf = buf[idx:]
            if len(buf) < FRAME_SIZE:
                break
            frame = bytes(buf[:FRAME_SIZE])
            buf = buf[FRAME_SIZE:]
            result = parse_frame(frame)
            if result is None:
                continue
            _, bar_raw, _ = result
            for i in range(8):
                sums[i] += bar_raw[i]
            count += 1

        time.sleep(0.001)

    offsets = [s // num_samples for s in sums]
    print(f"Tare offsets: {offsets}")
    return offsets


def monitor(port: str, show_raw: bool = False, do_tare: bool = False) -> None:
    """Main monitor loop."""
    print(f"Opening {port} at 921600 baud...")
    ser = serial.Serial(port, 921600, timeout=0)
    time.sleep(2)  # wait for ESP32 boot
    ser.reset_input_buffer()

    offsets = [0] * 8
    if do_tare:
        offsets = collect_tare(ser)

    buf = bytearray()
    frames_ok = 0
    frames_bad = 0
    t_start = time.monotonic()
    last_print = 0.0

    ch_labels = ["L-TL", "L-TR", "L-BL", "L-BR",
                 "R-TL", "R-TR", "R-BL", "R-BR"]

    print("\n" + "=" * 72)
    print("Shanktuary Force Plate Monitor")
    print("=" * 72)
    if show_raw:
        print("Mode: RAW ADC counts")
    else:
        print("Mode: Tare-adjusted counts (use --tare for zero calibration)")
    print("Press Ctrl+C to quit\n")

    try:
        while True:
            avail = ser.in_waiting
            if avail > 0:
                buf.extend(ser.read(avail))

            parsed_this_round = False
            while len(buf) >= FRAME_SIZE:
                idx = buf.find(SYNC)
                if idx < 0:
                    buf = buf[-1:]
                    break
                if idx > 0:
                    frames_bad += idx  # bytes discarded
                    buf = buf[idx:]
                if len(buf) < FRAME_SIZE:
                    break

                frame = bytes(buf[:FRAME_SIZE])
                buf = buf[FRAME_SIZE:]

                result = parse_frame(frame)
                if result is None:
                    frames_bad += 1
                    continue

                frames_ok += 1
                parsed_this_round = True
                device_ts, bar_raw, beam_raw = result

                # Only print at ~10 Hz to keep terminal readable
                now = time.monotonic()
                if now - last_print < 0.1:
                    continue
                last_print = now

                elapsed = now - t_start
                fps = frames_ok / elapsed if elapsed > 0 else 0

                if show_raw:
                    values = bar_raw
                else:
                    values = [bar_raw[i] - offsets[i] for i in range(8)]

                # Build display
                left_total = sum(values[:4])
                right_total = sum(values[4:])
                grand_total = left_total + right_total

                parts = [f"{ch_labels[i]}:{values[i]:>8}" for i in range(8)]
                line = "  ".join(parts)

                sys.stdout.write(
                    f"\r{line}"
                    f"  | L={left_total:>9}  R={right_total:>9}"
                    f"  Tot={grand_total:>10}"
                    f"  Beam={beam_raw[0]:>8},{beam_raw[1]:>8}"
                    f"  {fps:.0f}Hz"
                    "   "
                )
                sys.stdout.flush()

            if not parsed_this_round:
                time.sleep(0.001)

    except KeyboardInterrupt:
        elapsed = time.monotonic() - t_start
        print(f"\n\nStopped. {frames_ok} frames in {elapsed:.1f}s "
              f"({frames_ok/elapsed:.1f} Hz), {frames_bad} errors")
    finally:
        ser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Shanktuary Force Plate Monitor")
    parser.add_argument("--port", "-p", default=None,
                        help="Serial port (auto-detect if omitted)")
    parser.add_argument("--raw", "-r", action="store_true",
                        help="Show raw ADC counts (no tare subtraction)")
    parser.add_argument("--tare", "-t", action="store_true",
                        help="Tare (zero) channels on startup")
    args = parser.parse_args()

    port = args.port or find_esp32_port()
    if port is None:
        print("ERROR: ESP32 not found. Specify --port or check USB connection.")
        sys.exit(1)

    monitor(port, show_raw=args.raw, do_tare=args.tare)


if __name__ == "__main__":
    main()
