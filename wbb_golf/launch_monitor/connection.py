"""Nova launch monitor connection thread using mDNS discovery and TCP streaming."""

from __future__ import annotations

import json
import socket
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtCore import QThread, pyqtSignal

from .data_types import NovaShot, _first_numeric

OPENAPI_SERVICE_TYPE = "_openapi-nova._tcp.local."
DEFAULT_OPENAPI_PORT = 2921


# ---------------------------------------------------------------------------
# JSON stream parser (reused from nova_forwarder.py)
# ---------------------------------------------------------------------------

def extract_json_objects(buffer: str) -> Tuple[List[str], str]:
    """Extract complete JSON objects from a streaming buffer.

    Returns (list_of_json_strings, remaining_buffer).
    """
    objects: List[str] = []
    decoder = json.JSONDecoder()

    # Phase 1: newline-delimited JSON
    while "\n" in buffer:
        line, buffer = buffer.split("\n", 1)
        line = line.strip()
        if not line:
            continue
        try:
            json.loads(line)
            objects.append(line)
        except json.JSONDecodeError:
            pass

    # Phase 2: clean up partial buffer
    buffer = buffer.lstrip()
    if buffer and buffer[0] not in "{[":
        brace_positions = [
            idx for idx in (buffer.find("{"), buffer.find("[")) if idx != -1
        ]
        if brace_positions:
            buffer = buffer[min(brace_positions):]
        elif len(buffer) > 8192:
            buffer = ""

    # Phase 3: concatenated JSON via raw_decode
    while buffer:
        try:
            parsed_obj, end_idx = decoder.raw_decode(buffer)
            objects.append(json.dumps(parsed_obj))
            buffer = buffer[end_idx:].lstrip()
        except json.JSONDecodeError:
            break

    return objects, buffer


# ---------------------------------------------------------------------------
# mDNS discovery helpers (reused from nova_forwarder.py)
# ---------------------------------------------------------------------------

@dataclass
class ServiceEndpoint:
    host: str
    port: int
    name: str
    properties: Dict[str, str]


def _decode_txt_properties(properties: Dict[bytes, bytes]) -> Dict[str, str]:
    decoded: Dict[str, str] = {}
    for key, value in properties.items():
        k = key.decode("utf-8", errors="ignore") if isinstance(key, bytes) else str(key)
        v = (
            value.decode("utf-8", errors="ignore")
            if isinstance(value, bytes)
            else str(value)
        )
        decoded[k] = v
    return decoded


def _first_ipv4_address(info: Any) -> Optional[str]:
    addresses: list = []
    try:
        addresses = info.parsed_addresses()
    except Exception:
        addresses = []
    if addresses:
        return addresses[0]
    if info.addresses:
        return socket.inet_ntoa(info.addresses[0])
    return None


def _to_endpoint(info: Any, name: str) -> Optional[ServiceEndpoint]:
    if info is None:
        return None
    host = _first_ipv4_address(info)
    if not host:
        return None
    return ServiceEndpoint(
        host=host,
        port=info.port,
        name=name,
        properties=_decode_txt_properties(info.properties or {}),
    )


class _OpenAPIServiceListener:
    def __init__(self, serial_filter: Optional[str]) -> None:
        self.serial_filter = serial_filter.upper() if serial_filter else None
        self.endpoint: Optional[ServiceEndpoint] = None

    def add_service(self, zc: Any, service_type: str, name: str) -> None:
        info = zc.get_service_info(service_type, name)
        endpoint = _to_endpoint(info, name)
        if endpoint is None:
            return
        if not self._matches_filter(endpoint):
            return
        self.endpoint = endpoint

    def update_service(self, zc: Any, service_type: str, name: str) -> None:
        self.add_service(zc, service_type, name)

    def remove_service(self, zc: Any, service_type: str, name: str) -> None:
        return

    def _matches_filter(self, endpoint: ServiceEndpoint) -> bool:
        if not self.serial_filter:
            return True
        serial = endpoint.properties.get("serial", "").upper()
        return (
            serial == self.serial_filter
            or serial.endswith(self.serial_filter)
            or self.serial_filter in endpoint.name.upper()
        )


def discover_openapi_service(
    timeout: float, serial_filter: Optional[str]
) -> Optional[ServiceEndpoint]:
    """Discover a Nova launch monitor via mDNS. Imports zeroconf lazily."""
    from zeroconf import ServiceBrowser, Zeroconf

    zc = Zeroconf()
    listener = _OpenAPIServiceListener(serial_filter)
    browser = ServiceBrowser(zc, OPENAPI_SERVICE_TYPE, listener)
    try:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if listener.endpoint is not None:
                return listener.endpoint
            time.sleep(0.1)
        return None
    finally:
        browser.cancel()
        zc.close()


# ---------------------------------------------------------------------------
# OpenGolfCoach enrichment helpers (reused from nova_forwarder.py)
# ---------------------------------------------------------------------------

def _normalize_ogc_output(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    nested = raw.get("open_golf_coach")
    if isinstance(nested, dict):
        return nested
    return raw


def _build_ogc_input(nova_shot: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ball = nova_shot.get("BallData")
    if not isinstance(ball, dict):
        return None
    shot_data_options = nova_shot.get("ShotDataOptions")
    if isinstance(shot_data_options, dict) and shot_data_options.get("IsHeartBeat"):
        return None
    units = str(nova_shot.get("Units", "Yards"))
    uses_imperial = "yard" in units.lower() or "mph" in units.lower()
    ogc_input: Dict[str, Any] = {
        "vertical_launch_angle_degrees": _first_numeric(ball, "VLA") or 0.0,
        "horizontal_launch_angle_degrees": _first_numeric(ball, "HLA") or 0.0,
        "total_spin_rpm": _first_numeric(ball, "TotalSpin") or 0.0,
        "spin_axis_degrees": _first_numeric(ball, "SpinAxis") or 0.0,
    }
    speed = _first_numeric(ball, "Speed")
    if speed is not None:
        if uses_imperial:
            ogc_input["us_customary_units"] = {"ball_speed_mph": speed}
        else:
            ogc_input["ball_speed_meters_per_second"] = speed
    backspin = _first_numeric(ball, "BackSpin")
    sidespin = _first_numeric(ball, "SideSpin")
    if backspin is not None:
        ogc_input["backspin_rpm"] = backspin
    if sidespin is not None:
        ogc_input["sidespin_rpm"] = sidespin
    return ogc_input


def _enrich_shot_with_ogc(
    nova_obj: Dict[str, Any], ogc_output: Dict[str, Any]
) -> bool:
    changed = False
    has_club_data = False
    us_units_raw = ogc_output.get("us_customary_units")
    us_units = us_units_raw if isinstance(us_units_raw, dict) else {}
    club_data: Optional[Dict[str, Any]] = None
    existing_club_data = nova_obj.get("ClubData")
    if isinstance(existing_club_data, dict):
        club_data = existing_club_data

    def set_club_field(field: str, value: Optional[float]) -> None:
        nonlocal changed, has_club_data, club_data
        if value is None:
            return
        has_club_data = True
        if club_data is None:
            club_data = {}
            nova_obj["ClubData"] = club_data
            changed = True
        if club_data.get(field) != value:
            club_data[field] = value
            changed = True

    club_speed_mph = _first_numeric(us_units, "club_speed_mph")
    if club_speed_mph is None:
        club_speed_mph = _first_numeric(ogc_output, "club_speed_mph")
    if club_speed_mph is None:
        club_speed_ms = _first_numeric(
            ogc_output, "club_speed_meters_per_second", "club_speed_mps"
        )
        if club_speed_ms is not None:
            club_speed_mph = club_speed_ms / 0.44704
    set_club_field("Speed", club_speed_mph)
    set_club_field("SpeedAtImpact", club_speed_mph)
    set_club_field(
        "Path",
        _first_numeric(ogc_output, "club_path_degrees", "path_degrees", "club_path"),
    )
    set_club_field(
        "FaceToTarget",
        _first_numeric(
            ogc_output,
            "club_face_to_target_degrees",
            "face_to_target_degrees",
            "face_to_target",
        ),
    )
    set_club_field(
        "AngleOfAttack",
        _first_numeric(ogc_output, "angle_of_attack_degrees", "attack_angle_degrees"),
    )
    set_club_field(
        "Loft",
        _first_numeric(
            ogc_output, "dynamic_loft_degrees", "club_loft_degrees", "loft_degrees"
        ),
    )
    set_club_field(
        "Lie",
        _first_numeric(ogc_output, "lie_angle_degrees", "club_lie_degrees"),
    )
    smash_factor = _first_numeric(ogc_output, "smash_factor")
    if smash_factor is not None:
        set_club_field("SmashFactor", smash_factor)

    if has_club_data:
        shot_data_options = nova_obj.get("ShotDataOptions")
        if isinstance(shot_data_options, dict):
            options = shot_data_options
        else:
            options = {}
            nova_obj["ShotDataOptions"] = options
            changed = True
        if options.get("ContainsClubData") is not True:
            options["ContainsClubData"] = True
            changed = True
        if options.get("ContainsBallData") is not True:
            options["ContainsBallData"] = True
            changed = True

    return changed


def _maybe_enrich_with_ogc(payload: str) -> str:
    """Attempt OGC enrichment; return original payload if unavailable."""
    try:
        import opengolfcoach
    except ImportError:
        return payload

    try:
        obj = json.loads(payload)
    except json.JSONDecodeError:
        return payload
    if not isinstance(obj, dict):
        return payload
    ogc_input = _build_ogc_input(obj)
    if ogc_input is None:
        return payload
    try:
        raw_output = opengolfcoach.calculate_derived_values(json.dumps(ogc_input))
        ogc_output = _normalize_ogc_output(json.loads(raw_output))
    except Exception:
        return payload
    if not ogc_output:
        return payload
    if not _enrich_shot_with_ogc(obj, ogc_output):
        return payload
    return json.dumps(obj, separators=(",", ":"))


# ---------------------------------------------------------------------------
# NovaConnectionThread
# ---------------------------------------------------------------------------

class NovaConnectionThread(QThread):
    """Background thread that discovers and streams data from a Nova launch monitor."""

    shot_received = pyqtSignal(object)       # NovaShot
    connection_changed = pyqtSignal(bool)     # True=connected, False=disconnected
    error = pyqtSignal(str)
    status_message = pyqtSignal(str)

    def __init__(
        self,
        serial_filter: str | None = None,
        source_host: str | None = None,
        source_port: int = DEFAULT_OPENAPI_PORT,
        ogc_enabled: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self._serial_filter = serial_filter
        self._source_host = source_host
        self._source_port = source_port
        self._ogc_enabled = ogc_enabled
        self._running = False

    def run(self) -> None:
        self._running = True

        while self._running:
            # --- Resolve endpoint ---
            endpoint = None
            if self._source_host:
                endpoint = ServiceEndpoint(
                    host=self._source_host,
                    port=self._source_port,
                    name="manual-source",
                    properties={},
                )
            else:
                self.status_message.emit("Searching for Nova...")
                try:
                    endpoint = discover_openapi_service(5.0, self._serial_filter)
                except Exception as exc:
                    self.error.emit(str(exc))
                    return

            if endpoint is None:
                if not self._running:
                    break
                self.status_message.emit("No Nova found, retrying...")
                # Wait with early exit check
                for _ in range(20):  # 2 seconds in 0.1s increments
                    if not self._running:
                        return
                    time.sleep(0.1)
                continue

            # --- Connect and stream ---
            serial = endpoint.properties.get("serial", "unknown")
            self.status_message.emit(
                f"Connecting to Nova at {endpoint.host}:{endpoint.port}"
            )
            try:
                self._stream(endpoint)
            except (ConnectionError, OSError, socket.timeout) as exc:
                if self._running:
                    self.status_message.emit(f"Connection lost: {exc}")
                    self.connection_changed.emit(False)
                    # Reconnect delay with early exit
                    for _ in range(20):
                        if not self._running:
                            return
                        time.sleep(0.1)

    def _stream(self, endpoint: ServiceEndpoint) -> None:
        """Connect to Nova and stream JSON shots."""
        with socket.create_connection(
            (endpoint.host, endpoint.port), timeout=5.0
        ) as sock:
            sock.settimeout(1.0)  # 1s timeout for responsive stop
            self.connection_changed.emit(True)
            serial = endpoint.properties.get("serial", "unknown")
            self.status_message.emit(
                f"Connected to Nova (serial={serial})"
            )

            buffer = ""
            while self._running:
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    raise ConnectionError("Nova connection closed")

                buffer += chunk.decode("utf-8", errors="ignore")
                objects, buffer = extract_json_objects(buffer)

                for payload in objects:
                    if self._ogc_enabled:
                        payload = _maybe_enrich_with_ogc(payload)

                    try:
                        obj = json.loads(payload)
                    except json.JSONDecodeError:
                        continue

                    shot = NovaShot.from_json_dict(obj)
                    if shot.is_heartbeat:
                        continue

                    self.shot_received.emit(shot)

    def stop(self) -> None:
        """Signal the thread to stop and wait for it."""
        self._running = False
        self.wait(5000)
