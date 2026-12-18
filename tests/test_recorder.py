"""Recorder runs the microphone in a helper process, so a CoreAudio deadlock
can be cleared by killing the helper. These tests use real helper processes
with fake streams (tests/fake_streams.py)."""

import time

import pytest

from hushtype.recorder import SAMPLE_RATE, Recorder


def _recorder(stream: str) -> Recorder:
    return Recorder(
        stream_factory=f"fake_streams:{stream}", start_timeout=2.0, stop_timeout=0.5
    )


@pytest.fixture
def recorders():
    made = []
    yield lambda stream: made.append(_recorder(stream)) or made[-1]
    for r in made:
        r.close()


def test_sample_rate():
    assert SAMPLE_RATE == 16000


def test_records_and_returns_audio(recorders):
    r = recorders("OkStream")
    r.start()
    audio = r.stop()
    assert audio.shape == (320,) and audio.dtype.name == "float32"
    assert abs(audio[0] - 0.1) < 1e-6 and abs(audio[-1] - 0.2) < 1e-6
    assert r.last_stop_hung is False


def test_helper_is_reused_between_healthy_recordings(recorders):
    r = recorders("OkStream")
    r.start()
    r.stop()
    pid = r.helper_pid
    r.start()
    r.stop()
    assert r.helper_pid == pid


def test_deadlocked_stop_keeps_audio_and_replaces_helper(recorders):
    r = recorders("HangOnStop")
    r.start()
    old_pid = r.helper_pid
    t0 = time.monotonic()
    audio = r.stop()
    assert time.monotonic() - t0 < 2.0  # did not wait forever
    assert audio.shape == (320,)  # the dictation is kept
    assert r.last_stop_hung is True
    assert r.helper_pid != old_pid  # fresh helper, clean microphone


def test_recording_works_again_after_a_deadlock(recorders):
    r = recorders("HangOnStop")
    r.start()
    r.stop()  # deadlocks, helper replaced
    r.start()
    assert r.stop().shape == (320,)


def test_hung_start_raises_instead_of_freezing(recorders):
    r = recorders("HangOnStart")
    t0 = time.monotonic()
    with pytest.raises(RuntimeError):
        r.start()
    assert time.monotonic() - t0 < 6.0  # two bounded attempts, then give up


def test_crashed_helper_is_respawned(recorders):
    r = recorders("OkStream")
    r.start()
    r.stop()
    r._proc.kill()
    r._proc.wait()
    r.start()
    assert r.stop().shape == (320,)


def test_stop_without_start_returns_empty(recorders):
    r = recorders("OkStream")
    assert r.stop().shape == (0,)


def test_device_change_is_fixed_by_a_fresh_helper(recorders, tmp_path, monkeypatch):
    # unplugging a headset leaves the helper's device list stale
    monkeypatch.setenv("FAKE_MARKER", str(tmp_path / "failed-once"))
    r = recorders("FailsInFirstHelper")
    old_pid = r.helper_pid
    r.start()
    assert r.helper_pid != old_pid
    assert r.last_start_retried is True
    assert r.stop().shape == (320,)


def test_mic_error_in_a_fresh_helper_is_reported(recorders):
    r = recorders("AlwaysFails")
    with pytest.raises(RuntimeError, match="no input device"):
        r.start()


def test_requests_without_a_helper_return_none(recorders):
    r = recorders("OkStream")
    r.close()  # as after a restart that failed
    assert r._request("start", 0.1) is None
    assert r._reply(0.1) is None


def test_messages_are_plain_bytes_not_pickles():
    import pickle
    from multiprocessing import Pipe

    import numpy as np

    from hushtype.recorder import _decode, _send

    a, b = Pipe()
    _send(a, "audio", np.array([0.5, -0.25], dtype=np.float32).tobytes())
    raw = b.recv_bytes()
    assert raw.startswith(b"audio\0")
    kind, audio = _decode(raw)
    assert kind == "audio" and audio.tolist() == [0.5, -0.25]
    # a pickle is read as text, never loaded
    kind, text = _decode(pickle.dumps(("ok", None)))
    assert kind != "ok" and isinstance(text, str)


# -- live level for the recording bubble ------------------------------------


def test_loudness_is_zero_for_silence_and_empty_audio():
    import numpy as np

    from hushtype.recorder import loudness

    assert loudness(np.zeros(0, dtype=np.float32)) == 0.0
    assert loudness(np.zeros(1600, dtype=np.float32)) == 0.0


def test_loudness_grows_with_volume_and_stays_between_0_and_1():
    import numpy as np

    from hushtype.recorder import loudness

    levels = [
        loudness(np.full(1600, a, dtype=np.float32))
        for a in (0.001, 0.005, 0.02, 0.1, 0.9)
    ]
    assert levels == sorted(levels)
    assert all(0.0 <= v <= 1.0 for v in levels)
    assert levels[0] < 0.1  # room noise barely moves the bars
    assert levels[-1] == 1.0  # shouting is capped


def test_level_is_zero_when_not_recording(recorders):
    r = recorders("OkStream")
    assert r.level() == 0.0


def test_level_reports_the_microphone_while_recording(recorders):
    r = recorders("OkStream")
    r.start()
    assert 0.9 < r.level() <= 1.0  # the fake mic delivers 0.1 and 0.2
    r.stop()
    assert r.level() == 0.0


def test_level_checks_do_not_disturb_the_recording(recorders):
    r = recorders("OkStream")
    r.start()
    for _ in range(25):
        r.level()
    audio = r.stop()
    assert audio.shape == (320,)
    assert r.last_stop_hung is False
    r.start()  # and the next recording is clean too
    assert r.stop().shape == (320,)
