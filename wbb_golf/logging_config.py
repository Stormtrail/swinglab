"""Application-wide logging configuration."""

import logging
import os
import sys
from pathlib import Path


def get_log_dir() -> Path:
    """Return the directory for log files."""
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ShanktaurySwingLab"
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support" / "ShanktaurySwingLab"
        else:
            base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ShanktaurySwingLab"
    else:
        base = Path(__file__).resolve().parent.parent
    log_dir = base / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def setup_logging() -> None:
    """Configure root logger to write to both console and a rotating log file."""
    log_dir = get_log_dir()
    log_file = log_dir / "shanktuary.log"

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # File handler — keeps last 3 logs, 2MB each
    from logging.handlers import RotatingFileHandler
    file_handler = RotatingFileHandler(
        log_file, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    # Console handler — INFO and above
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(fmt)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(file_handler)
    root.addHandler(console_handler)

    logging.getLogger("shanktuary").info(
        "Shanktuary Swing Lab started — log file: %s", log_file
    )
