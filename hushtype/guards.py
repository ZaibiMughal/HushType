import re
from pathlib import Path

import numpy as np

# Only a dead or muted microphone is this quiet. Quiet but real speech (a
# headset mic at a low input volume measures around 0.001 to 0.004) must still
# be transcribed, so it is boosted instead of dropped.
SILENCE_RMS = 0.0005
_LOW_ENERGY_RMS = 0.01
_TARGET_RMS = 0.05
_MAX_GAIN = 30.0

_HALLUCINATIONS = {
    "thank you",
    "thanks",
    "thank you for watching",
    "thanks for watching",
    "please subscribe",
    "subscribe",
    "thank you so much",
    "you",
    "bye",
    "thanks for listening",
    "see you in the next video",
}


def dictionary_terms(dictionary_path: str) -> list[str]:
    path = Path(dictionary_path)
    if not path.exists():
        return []
    return [t.strip() for t in path.read_text().splitlines() if t.strip()]


def build_initial_prompt(
    dictionary_path: str, hints: tuple[str, ...] = ()
) -> str | None:
    """Whisper prompt: on-screen hints first, then the dictionary. Whisper
    keeps only the last ~220 prompt tokens, so the dictionary goes last and
    always survives."""
    terms = dictionary_terms(dictionary_path)
    parts = []
    if hints:
        parts.append("Context: " + ", ".join(hints) + ".")
    if terms:
        parts.append("Glossary: " + ", ".join(terms) + ".")
    prompt = " ".join(parts)
    if len(prompt) > 800:  # keep the end, cut at a word boundary
        prompt = prompt[-800:].split(" ", 1)[-1]
    return prompt or None


def rms(audio: np.ndarray) -> float:
    if audio.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))


def is_silent(audio: np.ndarray) -> bool:
    return rms(audio) < SILENCE_RMS


def boost(audio: np.ndarray) -> np.ndarray:
    """Raise quiet recordings to a normal speaking level for Whisper."""
    level = rms(audio)
    if level == 0.0 or level >= _TARGET_RMS:
        return audio
    gain = min(_TARGET_RMS / level, _MAX_GAIN)
    return np.clip(audio * gain, -1.0, 1.0).astype(np.float32)


def is_hallucination(text: str, audio: np.ndarray) -> bool:
    if rms(audio) >= _LOW_ENERGY_RMS:
        return False
    normalized = re.sub(r"[^\w\s]", "", text).strip().lower()
    return normalized in _HALLUCINATIONS
