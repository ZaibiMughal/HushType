"""Keeps the last few recordings on disk so a dictation can be transcribed
again if anything goes wrong after the key is released."""

import time
import wave
from pathlib import Path

import numpy as np

from hushtype.recorder import SAMPLE_RATE

KEEP = 5


def save(audio: np.ndarray, folder: Path, keep: int = KEEP) -> Path:
    """Write audio as 16-bit WAV, then delete all but the newest `keep`."""
    folder.mkdir(parents=True, exist_ok=True)
    ns = time.time_ns()
    while True:  # names sort by time; nudge on the rare same-instant collision
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(ns // 10**9))
        path = folder / f"{stamp}-{ns % 10**9:09d}.wav"
        if not path.exists():
            break
        ns += 1
    write_wav(path, audio)
    for old in _all(folder)[:-keep]:
        old.unlink(missing_ok=True)
    return path


def write_wav(path: Path, audio: np.ndarray) -> None:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())


def latest(folder: Path) -> Path | None:
    found = _all(folder)
    return found[-1] if found else None


def load(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    return (pcm / 32767).astype(np.float32)


def _all(folder: Path) -> list[Path]:
    return sorted(folder.glob("*.wav")) if folder.exists() else []
