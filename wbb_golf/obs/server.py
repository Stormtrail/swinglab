"""WebSocket + HTTP server for OBS Browser Source overlay.

Runs in a background thread alongside the main Qt app.
Broadcasts metrics as JSON over WebSocket at ~10 Hz.
Serves the overlay HTML page over HTTP on the same port.

Usage from MainWindow:
    from wbb_golf.obs.server import OBSOverlayServer
    self._obs = OBSOverlayServer(port=9321)
    self._obs.start()
    # In _tick():
    self._obs.push(values_dict)
    # On shutdown:
    self._obs.stop()

OBS setup:
    Add Browser Source → URL: http://localhost:9321
    Width: 1920, Height: 1080 (or match your canvas)
"""

import asyncio
import json
import logging
import threading
import time
from http import HTTPStatus
from pathlib import Path

import websockets
from websockets.http11 import Request, Response

log = logging.getLogger("shanktuary.obs")

OVERLAY_HTML = Path(__file__).parent / "overlay.html"
LAYOUT_DIR = Path.home() / ".config" / "shanktuary"
LAYOUT_FILE = LAYOUT_DIR / "overlay_layout.json"


# All toggleable metrics with display labels, grouped by category
METRIC_CATALOG = [
    # Force Plate — Numbers
    ("phase", "Phase", "Force Plate"),
    ("total_kg", "Weight (kg)", "Force Plate"),
    ("cop_speed", "CoP Speed", "Force Plate"),
    ("torque_nm", "Torque (Nm)", "Force Plate"),
    ("compression", "Compression", "Force Plate"),
    ("force_bw", "Force (BW)", "Force Plate"),
    ("left_kg", "Left (kg)", "Force Plate"),
    ("right_kg", "Right (kg)", "Force Plate"),
    ("rms_sway", "RMS Sway", "Force Plate"),
    ("cop_path_length", "Path Length", "Force Plate"),
    ("stance_width", "Stance Width", "Force Plate"),
    ("bodyweight_kg", "Body Weight (kg)", "Force Plate"),
    # Force Plate — Visuals
    ("balance", "L/R Balance Bar", "Visuals"),
    ("cop_viz", "CoP Dot", "Visuals"),
    ("heatmap", "Pressure Heatmap", "Visuals"),
    ("force_trace", "Force Trace Graph", "Visuals"),
    ("balance_trace", "Balance Trace Graph", "Visuals"),
    ("skeleton", "Wire Skeleton", "Visuals"),
    # Nova Ball
    ("ball_speed", "Ball Speed", "Nova Ball"),
    ("ball_spin", "Spin (rpm)", "Nova Ball"),
    ("ball_vla", "Launch Angle", "Nova Ball"),
    ("ball_hla", "Horiz. Launch", "Nova Ball"),
    ("ball_side_spin", "Side Spin", "Nova Ball"),
    ("ball_back_spin", "Back Spin", "Nova Ball"),
    # Nova Club
    ("club_speed", "Club Speed", "Nova Club"),
    ("club_path", "Club Path", "Nova Club"),
    ("club_face", "Face Angle", "Nova Club"),
    ("club_aoa", "Angle of Attack", "Nova Club"),
    ("smash_factor", "Smash Factor", "Nova Club"),
]

# Default visible set
DEFAULT_VISIBLE = {
    "phase", "total_kg", "balance", "cop_viz", "cop_speed",
    "torque_nm", "compression", "force_bw",
    "heatmap", "force_trace", "balance_trace", "skeleton",
    "ball_speed", "ball_spin", "ball_vla",
    "club_speed", "club_path", "club_face",
}


def _load_layout() -> dict | None:
    """Load saved overlay layout from disk."""
    try:
        return json.loads(LAYOUT_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def _save_layout(layout: dict) -> None:
    """Save overlay layout to disk."""
    LAYOUT_DIR.mkdir(parents=True, exist_ok=True)
    LAYOUT_FILE.write_text(json.dumps(layout))


class OBSOverlayServer:
    """Lightweight server that pushes metrics to OBS via WebSocket."""

    def __init__(self, port: int = 9321) -> None:
        self._port = port
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._clients: set = set()
        self._latest: dict = {}
        self._running = False
        self._server = None
        self.visible_metrics: set[str] = set(DEFAULT_VISIBLE)
        self._layout: dict | None = _load_layout()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="obs-overlay")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        loop = self._loop
        if loop and self._thread and self._thread.is_alive():
            try:
                if not loop.is_closed():
                    async def _shutdown():
                        if self._server:
                            self._server.close()
                            await self._server.wait_closed()
                            self._server = None
                        for ws in list(self._clients):
                            await ws.close()
                        self._clients.clear()
                        loop.stop()

                    loop.call_soon_threadsafe(
                        lambda: asyncio.ensure_future(_shutdown(), loop=loop)
                    )
            except RuntimeError:
                pass  # Loop already closed
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
        self._loop = None

    def push(self, values: dict) -> None:
        """Called from the main thread to update metrics. Thread-safe."""
        clean = {}
        for k, v in values.items():
            if isinstance(v, (int, float, str, bool)):
                clean[k] = v
            elif isinstance(v, tuple):
                clean[k] = list(v)
            elif v is None:
                clean[k] = None
            else:
                clean[k] = str(v)
        # Include visibility config so the overlay knows what to show
        clean["_visible"] = list(self.visible_metrics)
        # Include layout so all clients share the same positions
        if self._layout is not None:
            clean["_layout"] = self._layout
        self._latest = clean

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._serve())
        except RuntimeError:
            pass  # Event loop stopped during shutdown
        except OSError as e:
            import sys
            print(f"OBS overlay: port {self._port} in use, overlay disabled ({e})",
                  file=sys.stderr)
        finally:
            self._loop.close()

    async def _serve(self) -> None:
        async def handler(ws):
            self._clients.add(ws)
            # Send current layout immediately on connect
            if self._layout is not None:
                try:
                    await ws.send(json.dumps({"_layout": self._layout}))
                except websockets.exceptions.ConnectionClosed:
                    pass
            try:
                async for msg in ws:
                    await self._handle_client_message(msg, ws)
            finally:
                self._clients.discard(ws)

        def process_request(connection, request: Request) -> Response | None:
            """Serve overlay.html for plain HTTP GET requests, pass through WebSocket upgrades."""
            # If this is a WebSocket upgrade request, let it through
            if request.headers.get("Upgrade", "").lower() == "websocket":
                return None
            # Any non-WebSocket HTTP request: serve the overlay page.
            try:
                body = OVERLAY_HTML.read_bytes()
                return Response(
                    HTTPStatus.OK,
                    "OK",
                    websockets.datastructures.Headers({
                        "Content-Type": "text/html; charset=utf-8",
                    }),
                    body,
                )
            except FileNotFoundError:
                return Response(HTTPStatus.NOT_FOUND, "Not Found",
                                websockets.datastructures.Headers(), b"overlay.html not found")

        self._server = await websockets.serve(
            handler,
            "0.0.0.0",
            self._port,
            process_request=process_request,
        )

        # Broadcast loop at ~10 Hz
        while self._running:
            if self._clients and self._latest:
                msg = json.dumps(self._latest)
                dead = set()
                for ws in self._clients.copy():
                    try:
                        await ws.send(msg)
                    except websockets.exceptions.ConnectionClosed:
                        dead.add(ws)
                self._clients -= dead
            await asyncio.sleep(0.1)

        self._server.close()
        await self._server.wait_closed()

    async def _handle_client_message(self, raw: str, sender) -> None:
        """Handle incoming messages from overlay clients."""
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return

        if msg.get("type") == "save_layout":
            layout = msg.get("layout")
            if isinstance(layout, dict):
                self._layout = layout
                _save_layout(layout)
                log.info("Overlay layout saved (%d widgets)", len(layout))
                # Broadcast to all OTHER clients so OBS picks it up
                update = json.dumps({"_layout": layout})
                for ws in self._clients.copy():
                    if ws is sender:
                        continue
                    try:
                        await ws.send(update)
                    except websockets.exceptions.ConnectionClosed:
                        pass

        elif msg.get("type") == "reset_layout":
            self._layout = None
            try:
                LAYOUT_FILE.unlink()
            except OSError:
                pass
            log.info("Overlay layout reset to defaults")
            # Broadcast reset to all OTHER clients
            update = json.dumps({"_layout_reset": True})
            for ws in self._clients.copy():
                if ws is sender:
                    continue
                try:
                    await ws.send(update)
                except websockets.exceptions.ConnectionClosed:
                    pass

    @property
    def url(self) -> str:
        return f"http://localhost:{self._port}"

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()
