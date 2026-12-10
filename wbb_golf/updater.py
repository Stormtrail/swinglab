"""Auto-update checker — compares local version to releases.shanktuary.com."""

from __future__ import annotations

import json
import logging
import platform
import ssl
import subprocess
import sys
import threading
from importlib.metadata import version as pkg_version
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError
from pydantic import BaseModel, ConfigDict, HttpUrl, ValidationError, field_validator

log = logging.getLogger("shanktuary.updater")

MANIFEST_URL = "https://releases.shanktuary.com/latest.json"
DOWNLOAD_DIR = Path.home() / ".cache" / "shanktuary-updates"


class UpdateManifest(BaseModel):
    """Strict schema for the latest.json manifest on releases.shanktuary.com.

    extra='forbid' — a malformed or tampered manifest should never produce
    a successful update check.
    """

    model_config = ConfigDict(extra="forbid")

    version: str
    windows_url: HttpUrl | None = None
    linux_url: HttpUrl | None = None
    notes: str = ""

    @field_validator("version")
    @classmethod
    def _version_is_semver_like(cls, v: str) -> str:
        """Must look like N.N.N — lenient enough for pre-release suffixes."""
        parts = v.strip().lstrip("v").split(".")
        if len(parts) < 2:
            raise ValueError(f"version {v!r} is not semver-like")
        # First two parts must be ints; third can have suffixes.
        for p in parts[:2]:
            if not p.isdigit():
                raise ValueError(f"version {v!r} is not semver-like")
        return v


def _ssl_context() -> ssl.SSLContext:
    """Build an SSL context that works in PyInstaller frozen apps.

    On Windows, PyInstaller bundles may not find certifi's CA bundle.
    Fall back to the system certificate store, then to unverified as
    a last resort (better than silently failing the update check).
    """
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        ctx = ssl.create_default_context()
        # On Windows, load from the OS certificate store
        if sys.platform == "win32":
            ctx.load_default_certs()
        return ctx
    except Exception:
        log.warning("SSL certificate verification unavailable, using unverified context")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx


def development_revision() -> str | None:
    """Identify a source checkout without altering version comparison or remotes."""
    root = Path(__file__).resolve().parent.parent
    if getattr(sys, "frozen", False) or not (root / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True,
            text=True, timeout=1, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def current_version() -> str:
    """Return the installed package version string.

    Tries importlib.metadata first (works when pip-installed), then falls
    back to reading a bundled VERSION file (works in PyInstaller frozen apps).
    """
    try:
        return pkg_version("wbb-golf")
    except Exception:
        pass

    # Fallback for PyInstaller: read VERSION file bundled alongside the exe
    try:
        # PyInstaller sets sys._MEIPASS to the temp extraction dir
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent))
        version_file = base / "VERSION"
        if version_file.exists():
            return version_file.read_text().strip()
    except Exception:
        pass

    return "0.0.0"


def _parse_version(v: str) -> tuple[int, ...]:
    """Turn '0.5.24' into (0, 5, 24) for comparison."""
    parts = []
    for p in v.strip().lstrip("v").split("."):
        try:
            parts.append(int(p))
        except ValueError:
            break
    return tuple(parts)


def _is_newer(remote: str, local: str) -> bool:
    return _parse_version(remote) > _parse_version(local)


def check_for_update() -> dict | None:
    """Check releases.shanktuary.com for a newer version.

    Returns a dict with keys: version, windows_url, linux_url, notes
    or None if up to date or on error.  Non-blocking safe to call from
    a thread.
    """
    local = current_version()
    log.info("Update check: local=%s, url=%s", local, MANIFEST_URL)

    try:
        ctx = _ssl_context()
        req = Request(MANIFEST_URL, headers={"User-Agent": f"ShanktaurySwingLab/{local}"})
        with urlopen(req, timeout=10, context=ctx) as resp:
            raw = json.loads(resp.read())
    except (URLError, OSError, json.JSONDecodeError, ValueError) as e:
        log.warning("Update check failed: %s", e)
        return None

    try:
        manifest = UpdateManifest.model_validate(raw)
    except ValidationError as e:
        log.warning("Update manifest validation failed: %s", e)
        return None

    if not _is_newer(manifest.version, local):
        log.info("Up to date (remote=%s)", manifest.version)
        return None

    log.info("Update available: %s -> %s", local, manifest.version)
    # Return a dict for backward compat with download_url_for_platform()
    return {
        "version": manifest.version,
        "windows_url": str(manifest.windows_url) if manifest.windows_url else None,
        "linux_url": str(manifest.linux_url) if manifest.linux_url else None,
        "notes": manifest.notes,
    }


def download_url_for_platform(manifest: dict) -> str | None:
    """Return the download URL for the current platform, or None."""
    if sys.platform == "win32":
        return manifest.get("windows_url")
    elif sys.platform == "linux":
        url = manifest.get("linux_url")
        if url is None:
            log.warning("No Linux build available in this release")
        return url
    log.warning("No update available for platform: %s", sys.platform)
    return None


def download_update(url: str, progress_cb=None) -> Path | None:
    """Download the update binary to the cache directory.

    progress_cb(bytes_downloaded, total_bytes) is called periodically.
    Returns the path to the downloaded file, or None on failure.
    """
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = url.rsplit("/", 1)[-1]
    dest = DOWNLOAD_DIR / filename

    log.info("Downloading update: %s -> %s", url, dest)
    try:
        ctx = _ssl_context()
        req = Request(url, headers={"User-Agent": "ShanktaurySwingLab"})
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
    except (URLError, OSError) as e:
        log.error("Download failed: %s", e)
        return None

    log.info("Download complete: %s (%d bytes)", dest, dest.stat().st_size)
    return dest


def launch_installer(path: Path) -> None:
    """Launch the downloaded installer and exit the current process."""
    log.info("Launching installer: %s", path)
    if sys.platform == "win32":
        # Launch the Inno Setup installer
        subprocess.Popen([str(path)], close_fds=True)
    elif sys.platform == "linux":
        # Replace the AppImage
        path.chmod(0o755)
        # Try to find the running AppImage path
        appimage_path = Path(sys.executable).resolve()
        if "AppImage" in str(appimage_path) or appimage_path.suffix == ".AppImage":
            # Copy new AppImage over the old one
            import shutil
            shutil.copy2(str(path), str(appimage_path))
            log.info("AppImage replaced at %s", appimage_path)


class UpdateChecker:
    """Background update checker with callback for UI integration."""

    def __init__(self) -> None:
        self._manifest: dict | None = None
        self._thread: threading.Thread | None = None

    def check_async(self, callback) -> None:
        """Check for updates in the background.

        callback(manifest_or_none) is called on completion.
        """
        def _run():
            result = check_for_update()
            self._manifest = result
            callback(result)

        self._thread = threading.Thread(target=_run, daemon=True, name="update-check")
        self._thread.start()

    @property
    def manifest(self) -> dict | None:
        return self._manifest
