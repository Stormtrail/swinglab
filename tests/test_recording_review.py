import numpy as np
from wbb_golf.board.base import SensorReading
from wbb_golf.processing.cop import CoPCalculator, InvalidCoPSample
from wbb_golf.recording.recorder import SwingRecorder
from wbb_golf.recording.review import RecordingReview, CHECKPOINTS, consistency_range


def test_manual_reference_and_phase_alignment(tmp_path):
    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start()
    calc = CoPCalculator()
    for i in range(5):
        recorder.write(calc.compute(SensorReading(20, 20, 20, 20, i * .05)))
    recorder.stop()
    review = RecordingReview.load(path)
    review.reference = True
    for i, name in enumerate(CHECKPOINTS):
        review.set_checkpoint(name, i)
    loaded = RecordingReview.load(path)
    assert loaded.reference
    assert np.allclose(loaded.axis("phase"), np.arange(5))
    assert np.allclose(loaded.axis("impact"), [-.15, -.1, -.05, 0, .05])
    assert loaded.video_at(3) is None


def test_range_does_not_bridge_invalid_data(tmp_path):
    recorder = SwingRecorder(str(tmp_path))
    path = recorder.start()
    calc = CoPCalculator()
    for i in range(5):
        raw = SensorReading(20, 20, 20, 20, i * .05)
        recorder.write(InvalidCoPSample(raw, "test_gap") if i == 2 else calc.compute(raw))
    recorder.stop()
    review = RecordingReview.load(path)
    grid = np.linspace(0, .2, 5)
    low, high = consistency_range([review], "pct_left", "elapsed", grid)
    assert np.isnan(low[2])
    assert np.allclose(low[[0, 1, 3, 4]], 50)
    assert np.allclose(low, high, equal_nan=True)
