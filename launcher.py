"""Shanktuary Swing Lab Launcher — checks for updates before starting the app."""

import json
import logging
import os
import ssl
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError

MANIFEST_URL = "https://releases.shanktuary.com/latest.json"
APP_EXE = "ShanktaurySwingLab.exe"
CHECK_TIMEOUT = 8  # seconds

log = logging.getLogger("launcher")
logging.basicConfig(level=logging.INFO, format="%(message)s")


# -- Helpers ------------------------------------------------------------------

def _get_app_dir() -> Path:
    """Return the directory containing the launcher (and the main app)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


def _read_version(app_dir: Path) -> str:
    """Read the installed version from VERSION file."""
    for loc in [app_dir / "VERSION", app_dir / "_internal" / "VERSION"]:
        try:
            return loc.read_text().strip()
        except OSError:
            continue
    return "0.0.0"


def _parse_version(v: str) -> tuple[int, ...]:
    parts = []
    for p in v.strip().lstrip("v").split("."):
        try:
            parts.append(int(p))
        except ValueError:
            break
    return tuple(parts)


def _ssl_context() -> ssl.SSLContext:
    """Build an SSL context — certifi > system certs > unverified."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        ctx = ssl.create_default_context()
        if sys.platform == "win32":
            ctx.load_default_certs()
        return ctx
    except Exception:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx


def _check_for_update(local_version: str) -> dict | None:
    """Fetch manifest and return it if a newer version is available."""
    try:
        ctx = _ssl_context()
        req = Request(MANIFEST_URL,
                      headers={"User-Agent": f"SwingLabLauncher/{local_version}"})
        with urlopen(req, timeout=CHECK_TIMEOUT, context=ctx) as resp:
            data = json.loads(resp.read())
    except (URLError, OSError, json.JSONDecodeError, ValueError):
        return None

    remote = data.get("version", "0.0.0")
    if _parse_version(remote) > _parse_version(local_version):
        return data
    return None


def _download(url: str, dest: Path, progress_cb=None) -> bool:
    """Download *url* to *dest*, calling progress_cb(downloaded, total)."""
    try:
        ctx = _ssl_context()
        req = Request(url, headers={"User-Agent": "SwingLabLauncher"})
        with urlopen(req, timeout=300, context=ctx) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        progress_cb(downloaded, total)
        return True
    except (URLError, OSError):
        if dest.exists():
            dest.unlink(missing_ok=True)
        return False


def _launch_app(app_dir: Path) -> None:
    """Start the main application and exit."""
    exe = app_dir / APP_EXE
    if exe.exists():
        subprocess.Popen([str(exe)], close_fds=True)


def _write_update_script(installer_path: Path, app_dir: Path) -> Path:
    """Write a batch script to %TEMP% that runs the installer after we exit."""
    script = tempfile.NamedTemporaryFile(
        mode="w", suffix=".cmd", prefix="swinglab_update_",
        dir=tempfile.gettempdir(), delete=False,
    )
    script.write(f"""@echo off
timeout /t 2 /nobreak >nul
"{installer_path}" /SILENT /CLOSEAPPLICATIONS /NORESTART
if %ERRORLEVEL% NEQ 0 (
    echo Installer returned error %ERRORLEVEL%
)
start "" "{app_dir / APP_EXE}"
del "%~f0"
""")
    script.close()
    return Path(script.name)


# -- UI (tkinter) -------------------------------------------------------------

def _run_update_ui(manifest: dict, app_dir: Path) -> None:
    """Show a small progress window, download the update, hand off to batch."""
    import tkinter as tk
    from tkinter import ttk

    remote_version = manifest.get("version", "?")
    url = manifest.get("windows_url")
    if url is None:
        _launch_app(app_dir)
        return

    filename = url.rsplit("/", 1)[-1]
    dest = Path(tempfile.gettempdir()) / filename

    root = tk.Tk()
    root.title("Shanktuary Swing Lab")
    root.geometry("420x140")
    root.resizable(False, False)
    root.configure(bg="#1a1a2e")

    # Try to set the icon
    try:
        ico = _get_app_dir() / "assets" / "wbb-golf.ico"
        if ico.exists():
            root.iconbitmap(str(ico))
    except Exception:
        pass

    label = tk.Label(
        root,
        text=f"Updating to v{remote_version}...",
        font=("Segoe UI", 12),
        fg="#e0e0e0",
        bg="#1a1a2e",
    )
    label.pack(pady=(20, 8))

    progress = ttk.Progressbar(root, length=350, mode="determinate")
    progress.pack(pady=(0, 8))

    status = tk.Label(
        root,
        text="Downloading...",
        font=("Segoe UI", 9),
        fg="#888888",
        bg="#1a1a2e",
    )
    status.pack()

    cancel_event = threading.Event()
    done_event = threading.Event()
    success = [False]

    def on_progress(downloaded, total):
        if cancel_event.is_set():
            return
        if total > 0:
            pct = int(100 * downloaded / total)
            mb_done = downloaded / (1024 * 1024)
            mb_total = total / (1024 * 1024)
            root.after(0, lambda: progress.configure(value=pct))
            root.after(0, lambda: status.configure(
                text=f"{mb_done:.1f} / {mb_total:.1f} MB ({pct}%)"
            ))

    def download_thread():
        ok = _download(url, dest, progress_cb=on_progress)
        success[0] = ok
        done_event.set()
        root.after(0, on_download_done)

    def on_download_done():
        if success[0]:
            label.configure(text="Installing update...")
            status.configure(text="The app will start automatically.")
            root.after(500, finish_update)
        else:
            label.configure(text="Download failed")
            status.configure(text="Launching current version...")
            root.after(1500, launch_and_close)

    def finish_update():
        script = _write_update_script(dest, app_dir)
        # Launch the batch script detached so it survives our exit
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        DETACHED_PROCESS = 0x00000008
        subprocess.Popen(
            ["cmd.exe", "/c", str(script)],
            creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
            close_fds=True,
        )
        root.destroy()

    def launch_and_close():
        _launch_app(app_dir)
        root.destroy()

    def on_close():
        cancel_event.set()
        if dest.exists() and not done_event.is_set():
            dest.unlink(missing_ok=True)
        _launch_app(app_dir)
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    # Start download in background
    t = threading.Thread(target=download_thread, daemon=True)
    t.start()

    root.mainloop()


# -- Entry point --------------------------------------------------------------

def main():
    app_dir = _get_app_dir()
    local_version = _read_version(app_dir)
    log.info("Launcher: local version %s", local_version)

    # Quick update check
    manifest = _check_for_update(local_version)

    if manifest is None:
        log.info("Up to date, launching app")
        _launch_app(app_dir)
        return

    log.info("Update available: %s -> %s",
             local_version, manifest.get("version", "?"))

    if sys.platform == "win32":
        _run_update_ui(manifest, app_dir)
    else:
        # On non-Windows, just launch the app (no installer to run)
        _launch_app(app_dir)


if __name__ == "__main__":
    main()
