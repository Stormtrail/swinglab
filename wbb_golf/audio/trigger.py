"""Audio-triggered swing detection using microphone input.

Listens to the default audio input device and emits ``trigger_received`` when a
loud transient (e.g. club impact) is detected.  The algorithm uses a simple
energy-threshold approach with a refractory (cooldown) period to avoid
double-triggers from echoes or follow-through noise.

Requires the ``sounddevice`` package (optional dependency)::

    pip install sounddevice

Architecture
------------
This module mirrors ``NovaUDPTriggerThread``: a ``QThread`` that emits a
``trigger_received`` signal.  ``MainWindow`` connects this signal to the same
``_on_auto_trigger`` handler used by the Nova UDP trigger, so the two trigger
sources are interchangeable.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

_DEFAULT_SAMPLE_RATE = 44100
_DEFAULT_BLOCK_SIZE = 1024        # ~23 ms at 44.1 kHz
_DEFAULT_THRESHOLD = 0.25         # RMS amplitude (0–1 range, float32)
_DEFAULT_COOLDOWN_S = 2.0         # seconds between triggers


@dataclass(slots=True)
class AudioTriggerConfig:
    """Tunable parameters for audio impact detection."""

    sample_rate: int = _DEFAULT_SAMPLE_RATE
    block_size: int = _DEFAULT_BLOCK_SIZE
    threshold: float = _DEFAULT_THRESHOLD
    cooldown_s: float = _DEFAULT_COOLDOWN_S
    device: int | str | None = None  # None = system default input device


class AudioTriggerThread(QThread):
    """Background thread that listens to the microphone and fires on impact.

    Signals
    -------
    trigger_received
        Emitted once per detected impact (respects cooldown).
    level_changed(float)
        Emitted every block with the current RMS level (0–1), useful for
        a live meter in the UI.
    error(str)
        Emitted if the audio stream cannot be opened.
    """

    trigger_received = Signal()
    trigger_timestamped = Signal(float)
    level_changed = Signal(float)
    error = Signal(str)

    def __init__(
        self,
        config: AudioTriggerConfig | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._config = config or AudioTriggerConfig()
        self._running = False
        self._last_trigger: float = 0.0

    # -- public API ----------------------------------------------------------

    @property
    def config(self) -> AudioTriggerConfig:
        return self._config

    def set_threshold(self, value: float) -> None:
        """Thread-safe threshold update (takes effect on next block)."""
        self._config.threshold = max(0.0, min(1.0, value))

    # -- QThread entry -------------------------------------------------------

    def run(self) -> None:  # noqa: C901
        try:
            import sounddevice as sd
        except ImportError:
            self.error.emit(
                "Audio trigger needs: pip install sounddevice"
            )
            return

        self._running = True
        cfg = self._config

        try:
            stream = sd.InputStream(
                samplerate=cfg.sample_rate,
                blocksize=cfg.block_size,
                channels=1,
                dtype="float32",
                device=cfg.device,
            )
        except sd.PortAudioError as exc:
            self.error.emit(f"Audio input: {exc}")
            return

        try:
            stream.start()
            logger.info(
                "Audio trigger started (sr=%d, block=%d, thresh=%.3f, cooldown=%.1fs)",
                cfg.sample_rate, cfg.block_size, cfg.threshold, cfg.cooldown_s,
            )
            while self._running:
                data, overflowed = stream.read(cfg.block_size)
                if overflowed:
                    logger.debug("Audio input buffer overflowed")

                rms = float(np.sqrt(np.mean(data ** 2)))
                self.level_changed.emit(rms)

                if rms >= cfg.threshold:
                    now = time.monotonic()
                    if now - self._last_trigger >= cfg.cooldown_s:
                        self._last_trigger = now
                        logger.info("Audio trigger fired (rms=%.4f)", rms)
                        self.trigger_timestamped.emit(now)
                        self.trigger_received.emit()
        except sd.PortAudioError as exc:
            if self._running:
                self.error.emit(f"Audio stream error: {exc}")
        finally:
            stream.stop()
            stream.close()
            logger.info("Audio trigger stopped")

    def stop(self) -> None:
        """Signal the thread to stop and wait for it to finish."""
        self._running = False
        self.wait(5000)
