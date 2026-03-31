"""Watch the data directory for new recordings and signal auto-playback."""

import glob
import logging
import os

from PySide6.QtCore import QObject, QTimer, Signal, QFileSystemWatcher

log = logging.getLogger("shanktuary.folder_observer")


class ReplayFolderObserver(QObject):
    """Monitors a directory for new ``swing_*.csv`` files and emits *new_recording*.

    Uses :class:`QFileSystemWatcher` on the data directory.  A short debounce
    timer avoids firing while the recorder is still flushing data.
    """

    new_recording = Signal(str)  # absolute path to the new CSV

    DEBOUNCE_MS = 800

    def __init__(self, data_dir: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._data_dir = data_dir
        self._known: set[str] = set()
        self._pending: list[str] = []

        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._emit_pending)

        self._active = False

    # -- public API --

    def start(self) -> None:
        """Begin watching *data_dir* for new CSV recordings."""
        os.makedirs(self._data_dir, exist_ok=True)
        self._known = self._scan()
        if self._data_dir not in self._watcher.directories():
            self._watcher.addPath(self._data_dir)
        self._watcher.directoryChanged.connect(self._on_dir_changed)
        self._active = True
        log.info("ReplayFolderObserver started — watching %s (%d existing)",
                 self._data_dir, len(self._known))

    def stop(self) -> None:
        """Stop watching."""
        self._active = False
        try:
            self._watcher.directoryChanged.disconnect(self._on_dir_changed)
        except RuntimeError:
            pass
        if self._data_dir in self._watcher.directories():
            self._watcher.removePath(self._data_dir)
        self._debounce.stop()
        self._pending.clear()
        log.info("ReplayFolderObserver stopped")

    @property
    def active(self) -> bool:
        return self._active

    # -- internals --

    def _scan(self) -> set[str]:
        """Return the set of ``swing_*.csv`` paths currently in the directory."""
        pattern = os.path.join(self._data_dir, "swing_*.csv")
        return set(glob.glob(pattern))

    def _on_dir_changed(self, _path: str) -> None:
        if not self._active:
            return
        current = self._scan()
        new_files = sorted(current - self._known)
        if new_files:
            self._pending = new_files
            # Restart debounce so we wait for the recorder to finish flushing
            self._debounce.start(self.DEBOUNCE_MS)
        self._known = current

    def _emit_pending(self) -> None:
        """Emit *new_recording* for each file discovered after the debounce."""
        for path in self._pending:
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                log.info("New recording detected: %s", path)
                self.new_recording.emit(path)
        self._pending.clear()
