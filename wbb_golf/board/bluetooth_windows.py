"""Windows Bluetooth helper for Wii Balance Board pairing.

The Wii Balance Board requires a specific PIN during Bluetooth pairing.
The PIN is the HOST Bluetooth adapter's MAC address with the bytes reversed,
where each byte is converted to its character value.

This matches the algorithm used by WiiBalanceWalker (32Feet.NET / WiimoteLib).

Example:
    Host MAC:      38:FC:98:3B:B4:DC
    Reversed bytes: DC B4 3B 98 FC 38
    PIN characters: Ü ´ ; ˜ ü 8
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
        if result.returncode == 0 and result.stdout.strip():
            instance_id = result.stdout.strip()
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
    match = re.search(r'[0-9A-Fa-f]{12}', instance_id)
    if match:
        return match.group(0).upper()
    return None


def mac_to_wii_pin(mac_hex: str) -> str:
    """Convert a MAC address to the Wii Balance Board pairing PIN.

    The PIN is each byte of the MAC in reverse order, converted to its
    character value. This matches WiiBalanceWalker's AddressToWiiPin().

    Args:
        mac_hex: 12-character hex string, e.g. "38FC983BB4DC"

    Returns:
        The PIN as a character string, e.g. "Ü´;\\x98ü8"
    """
    mac_hex = mac_hex.replace(":", "").replace("-", "").upper()
    pairs = [mac_hex[i:i + 2] for i in range(0, 12, 2)]
    # Reverse the byte order and convert each to its character value
    return "".join(chr(int(pair, 16)) for pair in reversed(pairs))


def mac_has_zero_byte(mac_hex: str) -> bool:
    """Check if the MAC contains a 00 byte.

    A null byte in the PIN means the PIN contains a non-printable character.
    The PIN is still valid but may need to be copy-pasted rather than typed.
    """
    mac_hex = mac_hex.replace(":", "").replace("-", "").upper()
    pairs = [mac_hex[i:i + 2] for i in range(0, 12, 2)]
    return "00" in pairs


def mac_to_wii_pin_bytes(mac_hex: str) -> bytes:
    """Convert a MAC address to the Wii Balance Board pairing PIN as raw bytes.

    Returns the PIN as bytes (6 bytes, MAC reversed). This is the actual
    binary PIN value used by the Bluetooth pairing protocol.
    """
    mac_hex = mac_hex.replace(":", "").replace("-", "").upper()
    pairs = [mac_hex[i:i + 2] for i in range(0, 12, 2)]
    return bytes(int(pair, 16) for pair in reversed(pairs))


def mac_to_wii_pin_display(mac_hex: str) -> str:
    """Format the PIN for display, showing the actual characters.

    Returns the PIN characters that need to be entered during pairing.
    Non-printable characters are shown as visible placeholders.
    """
    pin_bytes = mac_to_wii_pin_bytes(mac_hex)
    chars = []
    for b in pin_bytes:
        if b == 0:
            chars.append("\u2400")  # Unicode SYMBOL FOR NULL (visible placeholder)
        elif b < 0x20 or b == 0x7F:
            chars.append(f"\\x{b:02X}")
        else:
            chars.append(chr(b))
    return "".join(chars)


def format_mac_display(mac_hex: str) -> str:
    """Format a MAC hex string for display: 'A1:B2:C3:D4:E5:F6'."""
    return ":".join(mac_hex[i:i + 2] for i in range(0, 12, 2))
