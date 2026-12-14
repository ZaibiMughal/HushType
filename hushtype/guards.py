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


# Whisper treats its prompt as the transcript so far. A labelled list
# ("Glossary: a, b.") was echoed back on about 1 in 15 real dictations, often
# as a loop ("Glossary, Vercel, Vercel, ...") that replaced the speech, so the
# prompt reads like ordinary speech instead.
_PROMPT_START = "Hello. I use "
_PROMPT_END = ". Okay, let's go."
_PROMPT_MAX_CHARS = 800
# the same word four or more times in a row: Whisper is stuck in a loop
_LOOP = re.compile(r"\b(\w+)(?:\W+\1\b){3}", re.IGNORECASE)


def build_initial_prompt(
    dictionary_path: str, hints: tuple[str, ...] = ()
) -> str | None:
    """Whisper prompt: one plain sentence naming the on-screen hints, then the
    dictionary. Whisper keeps only the last ~220 prompt tokens, so the
    dictionary goes last and the first hints are dropped when it is long."""
    dictionary = dictionary_terms(dictionary_path)
    terms = [h for h in hints if h not in dictionary] + dictionary
    if not terms:
        return None
    room = _PROMPT_MAX_CHARS - len(_PROMPT_START) - len(_PROMPT_END)
    while len(terms) > 1 and len(", ".join(terms)) > room:
        terms.pop(0)
    return _PROMPT_START + ", ".join(terms) + _PROMPT_END


def is_prompt_echo(text: str) -> bool:
    """Whisper repeated its prompt, or got stuck repeating one word."""
    return text.startswith(_PROMPT_START.strip()) or bool(_LOOP.search(text))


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
