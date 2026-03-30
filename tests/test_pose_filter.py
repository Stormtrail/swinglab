"""Tests for Butterworth pose trajectory filtering with auto cutoff."""

import math

import pytest

from wbb_golf.processing.pose_filter import (
    PoseTrajectoryFilter,
    auto_cutoff,
    TRUNK_CHANNELS,
    LIMB_CHANNELS,
    _MIN_CUTOFF_HZ,
    _MAX_CUTOFF_HZ,
)


# ---- auto_cutoff selection ----

class TestAutoCutoff:
    def test_trunk_lower_than_limb(self):
        """Trunk channels should get a lower cutoff than limb channels."""
        trunk_fc = auto_cutoff("hip_rotation_deg", 30.0)
        limb_fc = auto_cutoff("left_elbow_angle_deg", 30.0)
        assert trunk_fc < limb_fc

    def test_scales_with_sample_rate(self):
        """Higher sample rate → proportionally higher cutoff."""
        fc_30 = auto_cutoff("hip_rotation_deg", 30.0)
        fc_60 = auto_cutoff("hip_rotation_deg", 60.0)
        assert fc_60 > fc_30

    def test_clamps_minimum(self):
        """Very low sample rate shouldn't push cutoff below minimum."""
        fc = auto_cutoff("hip_rotation_deg", 8.0)
        assert fc >= _MIN_CUTOFF_HZ

    def test_clamps_maximum(self):
        """Very high sample rate shouldn't push cutoff above maximum."""
        fc = auto_cutoff("left_elbow_angle_deg", 200.0)
        assert fc <= _MAX_CUTOFF_HZ

    def test_respects_nyquist(self):
        """Cutoff must stay below Nyquist (sample_rate / 2)."""
        fc = auto_cutoff("left_elbow_angle_deg", 10.0)
        assert fc < 10.0 / 2.0

    def test_unknown_channel_gets_trunk_default(self):
        """Unrecognised channel names fall back to trunk (conservative) cutoff."""
        fc_unknown = auto_cutoff("some_future_angle", 30.0)
        fc_trunk = auto_cutoff("hip_rotation_deg", 30.0)
        assert fc_unknown == fc_trunk


# ---- PoseTrajectoryFilter ----

class TestPoseTrajectoryFilter:
    def test_dc_passthrough(self):
        """Constant values should pass through unchanged."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0)
        for _ in range(100):
            out = filt.filter_value("hip_rotation_deg", 45.0)
        assert out == pytest.approx(45.0, abs=0.1)

    def test_attenuates_noise(self):
        """High-frequency noise on a DC signal should be reduced."""
        filt = PoseTrajectoryFilter(sample_rate_hz=60.0)
        # Feed constant + alternating noise (+/-5 at 30 Hz)
        outputs = []
        for i in range(200):
            noise = 5.0 if i % 2 == 0 else -5.0
            out = filt.filter_value("hip_rotation_deg", 45.0 + noise)
            outputs.append(out)
        # After settling, output should be close to 45, noise suppressed
        assert abs(outputs[-1] - 45.0) < 1.5
        assert abs(outputs[-2] - 45.0) < 1.5

    def test_filter_dict(self):
        """filter() processes multiple channels at once."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0)
        values = {
            "hip_rotation_deg": 10.0,
            "left_elbow_angle_deg": 90.0,
        }
        out = filt.filter(values)
        assert "hip_rotation_deg" in out
        assert "left_elbow_angle_deg" in out
        # First sample passes through (filter initialisation)
        assert out["hip_rotation_deg"] == pytest.approx(10.0)
        assert out["left_elbow_angle_deg"] == pytest.approx(90.0)

    def test_none_values_passthrough(self):
        """None channel values are passed through without updating filter."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0)
        out = filt.filter({"left_elbow_angle_deg": None})
        assert out["left_elbow_angle_deg"] is None

    def test_disabled_passthrough(self):
        """When disabled, filter returns input unchanged."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0, enabled=False)
        # Feed noisy signal
        for i in range(50):
            noise = 5.0 if i % 2 == 0 else -5.0
            out = filt.filter_value("hip_rotation_deg", 45.0 + noise)
        # Last sample should be the raw input (not filtered)
        assert out == pytest.approx(40.0)  # 45 - 5

    def test_cutoff_overrides(self):
        """Explicit cutoff overrides should be used instead of auto."""
        filt = PoseTrajectoryFilter(
            sample_rate_hz=60.0,
            cutoff_overrides={"hip_rotation_deg": 2.0},
        )
        # Very low cutoff should smooth aggressively
        for _ in range(50):
            filt.filter_value("hip_rotation_deg", 0.0)
        # Step to 100 — with 2 Hz cutoff at 60 Hz, response is very slow
        out = filt.filter_value("hip_rotation_deg", 100.0)
        assert out < 50.0  # hasn't reached 100 yet

    def test_reset_clears_state(self):
        """After reset, first sample should pass through again."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0)
        for _ in range(50):
            filt.filter_value("hip_rotation_deg", 100.0)
        filt.reset()
        out = filt.filter_value("hip_rotation_deg", 42.0)
        assert out == pytest.approx(42.0)

    def test_sample_rate_change_rebuilds_filters(self):
        """Changing sample_rate_hz should clear and rebuild filters."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0)
        filt.filter_value("hip_rotation_deg", 10.0)
        assert len(filt._filters) == 1
        filt.sample_rate_hz = 60.0
        assert len(filt._filters) == 0
        assert filt.sample_rate_hz == 60.0


class TestPoseTrajectoryFilterSmoothing:
    """Integration-style tests: verify filtering actually smooths a noisy sine."""

    def _noisy_sine(self, n: int, freq: float, fs: float, noise_amp: float):
        """Generate n samples of sine + high-freq noise."""
        import random
        random.seed(42)
        samples = []
        for i in range(n):
            t = i / fs
            clean = math.sin(2 * math.pi * freq * t)
            noise = noise_amp * (2 * random.random() - 1)
            samples.append(clean + noise)
        return samples

    def test_trunk_smoothing_preserves_signal(self):
        """Low-freq sine (1 Hz) through trunk filter at 30fps should survive."""
        filt = PoseTrajectoryFilter(sample_rate_hz=30.0)
        samples = self._noisy_sine(300, freq=1.0, fs=30.0, noise_amp=0.3)
        outputs = [filt.filter_value("hip_rotation_deg", s) for s in samples]
        # After settling (drop first 60 samples), output amplitude should
        # be close to input amplitude (1.0), noise reduced
        settled = outputs[60:]
        amp = (max(settled) - min(settled)) / 2.0
        assert amp > 0.7  # signal preserved
        assert amp < 1.3  # not amplified

    def test_limb_channel_allows_faster_motion(self):
        """A 5 Hz sine through a limb channel should pass with less attenuation
        than the same signal through a trunk channel.

        At 30 fps: trunk cutoff ~6 Hz (near the signal), limb cutoff ~12 Hz
        (well above it), so the limb channel preserves more amplitude.
        """
        filt_limb = PoseTrajectoryFilter(sample_rate_hz=30.0)
        filt_trunk = PoseTrajectoryFilter(sample_rate_hz=30.0)
        samples = self._noisy_sine(300, freq=5.0, fs=30.0, noise_amp=0.0)

        out_limb = [filt_limb.filter_value("left_elbow_angle_deg", s) for s in samples]
        out_trunk = [filt_trunk.filter_value("hip_rotation_deg", s) for s in samples]

        amp_limb = (max(out_limb[60:]) - min(out_limb[60:])) / 2.0
        amp_trunk = (max(out_trunk[60:]) - min(out_trunk[60:])) / 2.0
        # Limb filter has higher cutoff → more of the 5 Hz signal passes
        assert amp_limb > amp_trunk
