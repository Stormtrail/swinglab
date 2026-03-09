"""Tests for signal filters."""

import math

import pytest

from wbb_golf.processing.filters import ButterworthLowPass, LowPassFilter, MovingAverage


# ---- ButterworthLowPass ----

class TestButterworthLowPass:
    def test_dc_passthrough(self):
        """A constant signal should pass through unchanged."""
        f = ButterworthLowPass(cutoff_hz=18.0, sample_rate_hz=60.0)
        for _ in range(100):
            y = f.update(5.0)
        assert y == pytest.approx(5.0, abs=0.01)

    def test_attenuates_high_frequency(self):
        """A signal at Nyquist should be heavily attenuated."""
        f = ButterworthLowPass(cutoff_hz=5.0, sample_rate_hz=60.0)
        # Feed alternating +1/-1 (30 Hz signal at 60 Hz sample rate)
        outputs = []
        for i in range(200):
            y = f.update(1.0 if i % 2 == 0 else -1.0)
            outputs.append(y)
        # After settling, amplitude should be very small
        assert abs(outputs[-1]) < 0.1
        assert abs(outputs[-2]) < 0.1

    def test_step_response_settles(self):
        """Step from 0 to 1 should settle near 1.0."""
        f = ButterworthLowPass(cutoff_hz=10.0, sample_rate_hz=60.0)
        # Initialize at 0
        for _ in range(50):
            f.update(0.0)
        # Step to 1
        for _ in range(100):
            y = f.update(1.0)
        assert y == pytest.approx(1.0, abs=0.01)

    def test_reset_clears_state(self):
        f = ButterworthLowPass(cutoff_hz=10.0, sample_rate_hz=60.0)
        f.update(100.0)
        f.reset()
        assert f.value is None
        # After reset, first sample should pass through
        y = f.update(5.0)
        assert y == pytest.approx(5.0)

    def test_first_sample_passes_through(self):
        f = ButterworthLowPass(cutoff_hz=18.0, sample_rate_hz=60.0)
        y = f.update(42.0)
        assert y == pytest.approx(42.0)

    def test_low_frequency_passes(self):
        """A sine wave well below cutoff should pass with minimal attenuation."""
        f = ButterworthLowPass(cutoff_hz=20.0, sample_rate_hz=60.0)
        fs = 60.0
        freq = 2.0  # 2 Hz sine, well below 20 Hz cutoff
        # Let filter settle for 2 seconds
        for i in range(int(fs * 2)):
            x = math.sin(2 * math.pi * freq * i / fs)
            f.update(x)
        # Now measure output amplitude over one cycle
        outputs = []
        for i in range(int(fs * 2), int(fs * 3)):
            x = math.sin(2 * math.pi * freq * i / fs)
            outputs.append(f.update(x))
        amplitude = (max(outputs) - min(outputs)) / 2.0
        # Should be close to 1.0 (input amplitude)
        assert amplitude > 0.85


# ---- LowPassFilter ----

class TestLowPassFilter:
    def test_first_sample(self):
        f = LowPassFilter(alpha=0.5)
        assert f.update(10.0) == pytest.approx(10.0)

    def test_smoothing(self):
        f = LowPassFilter(alpha=0.5)
        f.update(0.0)
        y = f.update(10.0)
        assert y == pytest.approx(5.0)

    def test_reset(self):
        f = LowPassFilter(alpha=0.5)
        f.update(10.0)
        f.reset()
        assert f.value is None


# ---- MovingAverage ----

class TestMovingAverage:
    def test_single_value(self):
        m = MovingAverage(window=5)
        assert m.update(10.0) == pytest.approx(10.0)

    def test_full_window(self):
        m = MovingAverage(window=3)
        m.update(1.0)
        m.update(2.0)
        y = m.update(3.0)
        assert y == pytest.approx(2.0)

    def test_window_slides(self):
        m = MovingAverage(window=2)
        m.update(1.0)
        m.update(3.0)
        y = m.update(5.0)
        # Window: [3.0, 5.0]
        assert y == pytest.approx(4.0)
