import subprocess

import numpy as np
import pytest

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def spoken_wav(tmp_path_factory):
    d = tmp_path_factory.mktemp("audio")
    aiff, wav = d / "t.aiff", d / "t.wav"
    subprocess.run(["say", "-o", str(aiff), "hello world this is a test"], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(aiff),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "f32le",
            str(wav),
        ],
        check=True,
    )
    return np.fromfile(wav, dtype=np.float32)


def test_transcribes_known_speech(spoken_wav):
    from hushtype.transcriber import Transcriber

    t = Transcriber("mlx-community/whisper-large-v3-turbo", "auto", "/nonexistent")
    t.warmup()
    text = t.transcribe(spoken_wav).lower()
    assert "hello world" in text
