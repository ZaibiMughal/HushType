import numpy as np

from flowlocal import recordings


def _audio(value=0.25, n=1600):
    return np.full(n, value, dtype=np.float32)


def test_save_and_load_round_trip(tmp_path):
    path = recordings.save(_audio(0.25), tmp_path)
    loaded = recordings.load(path)
    assert loaded.dtype == np.float32 and loaded.shape == (1600,)
    assert abs(loaded[0] - 0.25) < 1e-3


def test_latest_is_the_newest_recording(tmp_path):
    recordings.save(_audio(0.1), tmp_path)
    newest = recordings.save(_audio(0.2), tmp_path)
    assert recordings.latest(tmp_path) == newest


def test_keeps_only_the_last_five(tmp_path):
    saved = [recordings.save(_audio(i / 10), tmp_path) for i in range(8)]
    kept = sorted(tmp_path.glob("*.wav"))
    assert kept == saved[-5:]


def test_latest_none_when_nothing_saved(tmp_path):
    assert recordings.latest(tmp_path / "missing") is None


def test_loud_audio_is_clipped_not_wrapped(tmp_path):
    loaded = recordings.load(recordings.save(_audio(1.5), tmp_path))
    assert loaded[0] > 0.99
