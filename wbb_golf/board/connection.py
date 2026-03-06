"""Bluetooth pairing helper for Wii Balance Board.

On Linux: automated via bluetoothctl.
On Windows: manual pairing through Windows Bluetooth settings.
"""

import sys


def connect_board() -> None:
    """Platform-dispatched board connection helper."""
    if sys.platform == "linux":
        _connect_linux()
    elif sys.platform == "win32":
        _connect_windows()
    else:
        print(f"Unsupported platform: {sys.platform}")
        print("Pair the Wii Balance Board manually via your OS Bluetooth settings.")


def _connect_linux() -> None:
    """Scan for and pair the Wii Balance Board using bluetoothctl."""
    import subprocess
    import time

    WBB_OUI = "00:1E:35"  # Nintendo OUI prefix for Wii accessories
    timeout = 15

    print(f"Scanning for Wii Balance Board ({timeout}s)...")
    print("Press the red SYNC button inside the battery compartment.")

    # Start scanning
    subprocess.run(["bluetoothctl", "scan", "on"], timeout=2,
                   capture_output=True, text=True)
    time.sleep(timeout)
    subprocess.run(["bluetoothctl", "scan", "off"], timeout=2,
                   capture_output=True, text=True)

    # List discovered devices
    result = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True)
    mac = None
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            addr = parts[1]
            name = " ".join(parts[2:])
            if addr.startswith(WBB_OUI) or "Balance" in name or "Wii" in name:
                mac = addr
                break

    if mac is None:
        print("Wii Balance Board not found. Make sure the SYNC button was pressed.")
        return

    # Pair, trust, connect
    for cmd in [f"pair {mac}", f"trust {mac}", f"connect {mac}"]:
        result = subprocess.run(
            ["bluetoothctl", cmd.split()[0], mac],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            print(f"bluetoothctl {cmd} failed: {result.stderr.strip()}")
            return
        time.sleep(1)

    print(f"Connected to {mac}")


def _connect_windows() -> None:
    """Print instructions for pairing the board on Windows."""
    print("=== Wii Balance Board — Windows Pairing ===")
    print()
    print("1. Open Windows Settings > Bluetooth & devices")
    print("2. Click 'Add device' > Bluetooth")
    print("3. Press the red SYNC button inside the board's battery compartment")
    print("4. Select 'Nintendo RVL-WBC-01' when it appears")
    print("5. Once paired, click 'Connect Board' in the app")
