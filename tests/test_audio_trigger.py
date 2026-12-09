"""Tests for the audio trigger module."""

import threading
import time
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PySide6.QtCore import Qt

from wbb_golf.audio.trigger import AudioTriggerConfig, AudioTriggerThread


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_block(rms_level: float, block_size: int = 1024) -> np.ndarray:
    """Return a constant-amplitude float32 block with the given RMS."""
    return np.full((block_size, 1), rms_level, dtype=np.float32)


class FakeInputStream:
    """Minimal stand-in for sounddevice.InputStream."""

    def __init__(self, *, blocks: list[np.ndarray] | None = None, **_kw):
        self._blocks = list(blocks or [])
        self._idx = 0
        self._started = False

    def start(self):
        self._started = True

    def stop(self):
        self._started = False

    def close(self):
        pass

    def read(self, frames: int):
        if self._idx < len(self._blocks):
            data = self._blocks[self._idx]
            self._idx += 1
            return data, False
        # After exhausting blocks, return silence and signal thread to stop
        return np.zeros((frames, 1), dtype=np.float32), False


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAudioTriggerConfig:
    def test_defaults(self):
        cfg = AudioTriggerConfig()
        assert cfg.sample_rate == 44100
        assert cfg.block_size == 1024
        assert cfg.threshold == 0.25
        assert cfg.cooldown_s == 2.0
        assert cfg.device is None

    def test_custom_values(self):
        cfg = AudioTriggerConfig(sample_rate=22050, threshold=0.5, device=3)
        assert cfg.sample_rate == 22050
        assert cfg.threshold == 0.5
        assert cfg.device == 3


class TestAudioTriggerThread:
    def test_trigger_fires_on_loud_block(self):
        """A block above threshold should emit trigger_received."""
        loud = _make_block(0.5)       # well above default 0.25
        quiet = _make_block(0.01)

        fake_stream = FakeInputStream(blocks=[quiet, quiet, loud, quiet, quiet])
        triggered = threading.Event()
        timestamps = []

        with patch.dict("sys.modules", {"sounddevice": MagicMock()}):
            import sys
            sd_mock = sys.modules["sounddevice"]
            sd_mock.InputStream = lambda **kw: fake_stream
            sd_mock.PortAudioError = OSError

            thread = AudioTriggerThread()
            thread.trigger_timestamped.connect(timestamps.append, Qt.DirectConnection)
            thread.trigger_received.connect(
                lambda: triggered.set(), Qt.DirectConnection
            )

            # Stop the thread after a short time
            def stopper():
                time.sleep(0.5)
                thread.stop()

            t = threading.Thread(target=stopper, daemon=True)
            t.start()
            thread.start()
            thread.wait(3000)

            assert triggered.is_set(), "trigger_received should have fired"
            assert len(timestamps) == 1
            assert 0 < timestamps[0] <= time.monotonic()

    def test_cooldown_prevents_rapid_retrigger(self):
        """Two loud blocks in quick succession should only trigger once."""
        loud = _make_block(0.5)

        fake_stream = FakeInputStream(blocks=[loud, loud, loud])
        count = {"n": 0}

        with patch.dict("sys.modules", {"sounddevice": MagicMock()}):
            import sys
            sd_mock = sys.modules["sounddevice"]
            sd_mock.InputStream = lambda **kw: fake_stream
            sd_mock.PortAudioError = OSError

            cfg = AudioTriggerConfig(cooldown_s=10.0)  # long cooldown
            thread = AudioTriggerThread(config=cfg)
            thread.trigger_received.connect(
                lambda: count.__setitem__("n", count["n"] + 1),
                Qt.DirectConnection,
            )

            def stopper():
                time.sleep(0.5)
                thread.stop()

            t = threading.Thread(target=stopper, daemon=True)
            t.start()
            thread.start()
            thread.wait(3000)

            assert count["n"] == 1, f"Expected 1 trigger, got {count['n']}"

    def test_level_changed_emitted(self):
        """Every block should emit a level_changed signal."""
        blocks = [_make_block(0.1), _make_block(0.2)]
        fake_stream = FakeInputStream(blocks=blocks)
        levels = []

        with patch.dict("sys.modules", {"sounddevice": MagicMock()}):
            import sys
            sd_mock = sys.modules["sounddevice"]
            sd_mock.InputStream = lambda **kw: fake_stream
            sd_mock.PortAudioError = OSError

            thread = AudioTriggerThread()
            thread.level_changed.connect(
                lambda v: levels.append(v), Qt.DirectConnection
            )

            def stopper():
                time.sleep(0.5)
                thread.stop()

            t = threading.Thread(target=stopper, daemon=True)
            t.start()
            thread.start()
            thread.wait(3000)

            assert len(levels) >= 2, f"Expected >=2 level updates, got {len(levels)}"

    def test_error_when_sounddevice_missing(self):
        """If sounddevice is not importable, error signal should fire."""
        errors = []
        event = threading.Event()

        # Temporarily make sounddevice unimportable
        import sys
        saved = sys.modules.get("sounddevice")
        sys.modules["sounddevice"] = None  # forces ImportError

        try:
            thread = AudioTriggerThread()
            thread.error.connect(
                lambda msg: (errors.append(msg), event.set()),
                Qt.DirectConnection,
            )
            thread.start()
            thread.wait(3000)
            assert len(errors) == 1
            assert "sounddevice" in errors[0].lower()
        finally:
            if saved is not None:
                sys.modules["sounddevice"] = saved
            else:
                sys.modules.pop("sounddevice", None)

    def test_set_threshold_clamps(self):
        thread = AudioTriggerThread()
        thread.set_threshold(1.5)
        assert thread.config.threshold == 1.0
        thread.set_threshold(-0.5)
        assert thread.config.threshold == 0.0

    def test_stop_is_responsive(self):
        """Thread should stop within a reasonable time."""
        quiet = _make_block(0.01)
        fake_stream = FakeInputStream(blocks=[quiet] * 100)

        with patch.dict("sys.modules", {"sounddevice": MagicMock()}):
            import sys
            sd_mock = sys.modules["sounddevice"]
            sd_mock.InputStream = lambda **kw: fake_stream
            sd_mock.PortAudioError = OSError

            thread = AudioTriggerThread()
            thread.start()
            time.sleep(0.3)
            start = time.monotonic()
            thread.stop()
            elapsed = time.monotonic() - start
            assert elapsed < 2.0, f"stop() took {elapsed:.1f}s, expected < 2s"
