"""Benchmark whisper model candidates on this machine with a real spoken clip."""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

import mlx_whisper
import numpy as np

TEXT = (
    "Hey, can you draft a quick reply to the client saying we will deliver "
    "the automation workflow by Friday and schedule a call for next week"
)

CANDIDATES = [
    ("turbo-default", "mlx-community/whisper-large-v3-turbo", {}),
    (
        "turbo-tuned",
        "mlx-community/whisper-large-v3-turbo",
        dict(temperature=0.0, condition_on_previous_text=False),
    ),
    (
        "small-tuned",
        "mlx-community/whisper-small-mlx",
        dict(temperature=0.0, condition_on_previous_text=False),
    ),
    (
        "base-tuned",
        "mlx-community/whisper-base-mlx",
        dict(temperature=0.0, condition_on_previous_text=False),
    ),
]


def make_clip() -> np.ndarray:
    d = Path(tempfile.mkdtemp())
    aiff, raw = d / "b.aiff", d / "b.f32"
    subprocess.run(["say", "-o", str(aiff), TEXT], check=True)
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
            str(raw),
        ],
        check=True,
    )
    return np.fromfile(raw, dtype=np.float32)


def main():
    audio = make_clip()
    print(f"clip: {audio.shape[0] / 16000:.1f}s of speech", flush=True)
    for name, repo, opts in CANDIDATES:
        try:
            mlx_whisper.transcribe(
                np.zeros(8000, dtype=np.float32), path_or_hf_repo=repo
            )  # load + warm
            times = []
            for _ in range(3):
                t0 = time.perf_counter()
                result = mlx_whisper.transcribe(audio, path_or_hf_repo=repo, **opts)
                times.append(time.perf_counter() - t0)
            text = result["text"].strip()
            ok = "friday" in text.lower() and "automation" in text.lower()
            print(
                f"{name:15s} best={min(times):5.2f}s  avg={sum(times) / 3:5.2f}s  "
                f"accurate={'YES' if ok else 'CHECK'}  text={text[:80]!r}",
                flush=True,
            )
        except Exception as e:
            print(f"{name:15s} FAILED: {str(e)[:100]}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
