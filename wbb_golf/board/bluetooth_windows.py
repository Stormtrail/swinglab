"""Windows Bluetooth helper for Wii Balance Board pairing.

The Wii Balance Board requires a specific PIN during Bluetooth pairing.
The PIN is the HOST Bluetooth adapter's MAC address with the bytes reversed.
This matches the algorithm used by WiiBalanceWalker (32Feet.NET / WiimoteLib).

Example:
    Host MAC:  A1:B2:C3:D4:E5:F6
    PIN bytes: F6 E5 D4 C3 B2 A1  (reversed)
    PIN text:  the 6-byte string shown to the user for manual entry
"""

import subprocess
import re
import sys


def get_host_bluetooth_mac() -> str | None:
    """Return the local Bluetooth adapter MAC address as 'AABBCCDDEEFF'.

    Tries multiple detection methods and returns the first success,
    or None if no Bluetooth adapter is found.
    """
    if sys.platform != "win32":
        return None

    # Method 1: PowerShell — Get-PnpDevice Bluetooth radio address
    mac = _try_powershell_pnp()
    if mac:
        return mac

    # Method 2: Registry — BTHPORT parameters
    mac = _try_registry()
    if mac:
        return mac

    return None


def _try_powershell_pnp() -> str | None:
    """Query the Bluetooth radio MAC via PowerShell Get-PnpDevice."""
    try:
        ps_script = (
            "Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | "
            "Where-Object { $_.InstanceId -like 'BTHUSB*' -or $_.InstanceId -like 'USB*' } | "
            "ForEach-Object { $_.InstanceId } | Select-Object -First 1"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True, timeout=10,
        )
        # Instance ID looks like: BTHUSB\BthUsbInterface\5&AABBCCDDEEFF...
        # Or we try another approach — get the address property
        if result.returncode == 0 and result.stdout.strip():
            # Try to extract MAC from the instance ID
            instance_id = result.stdout.strip()
            # Some adapters have MAC in the hardware ID
            mac = _extract_mac_from_id(instance_id)
            if mac:
                return mac

        # Try alternative: query the Bluetooth radio address directly
        ps_script2 = (
            "$adapter = Get-NetAdapter -InterfaceDescription '*Bluetooth*' "
            "-ErrorAction SilentlyContinue | Select-Object -First 1; "
            "if ($adapter) { $adapter.MacAddress -replace '-','' }"
        )
        result2 = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script2],
            capture_output=True, text=True, timeout=10,
        )
        if result2.returncode == 0 and result2.stdout.strip():
            mac = result2.stdout.strip().replace("-", "").replace(":", "")
            if len(mac) == 12 and all(c in "0123456789ABCDEFabcdef" for c in mac):
                return mac.upper()

    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass
    return None


def _try_registry() -> str | None:
    """Read the Bluetooth adapter MAC from the Windows registry."""
    try:
        import winreg
        # The local Bluetooth address is stored as a REG_BINARY under BTHPORT
        key_path = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            val, reg_type = winreg.QueryValueEx(key, "LocalDeviceAddress")
            if isinstance(val, bytes) and len(val) >= 6:
                # Stored as little-endian 6 bytes
                mac = val[:6][::-1].hex().upper()
                return mac
    except (OSError, FileNotFoundError, ImportError):
        pass
    return None


def _extract_mac_from_id(instance_id: str) -> str | None:
    """Try to extract a 12-hex-digit MAC from a PnP instance ID."""
    # Look for 12 consecutive hex digits
    match = re.search(r'[0-9A-Fa-f]{12}', instance_id)
    if match:
        return match.group(0).upper()
    return None


def mac_to_wii_pin(mac_hex: str) -> str:
    """Convert a MAC address string to the Wii Balance Board pairing PIN.

    The PIN is the MAC bytes in reverse order, displayed as a hex string
    that the user types into the Windows Bluetooth pairing prompt.

    Args:
        mac_hex: 12-character hex string, e.g. "A1B2C3D4E5F6"

    Returns:
        The PIN string to enter during pairing, e.g. "F6E5D4C3B2A1"
    """
    mac_hex = mac_hex.replace(":", "").replace("-", "").upper()
    # Split into byte pairs and reverse
    pairs = [mac_hex[i:i + 2] for i in range(0, 12, 2)]
    return "".join(reversed(pairs))


def mac_to_wii_pin_display(mac_hex: str) -> str:
    """Format the PIN for display with separating spaces for readability.

    Returns something like "F6 E5 D4 C3 B2 A1" which is easier to read
    when typing into the Windows pairing dialog.
    """
    mac_hex = mac_hex.replace(":", "").replace("-", "").upper()
    pairs = [mac_hex[i:i + 2] for i in range(0, 12, 2)]
    return " ".join(reversed(pairs))


def format_mac_display(mac_hex: str) -> str:
    """Format a MAC hex string for display: 'A1:B2:C3:D4:E5:F6'."""
    return ":".join(mac_hex[i:i + 2] for i in range(0, 12, 2))
