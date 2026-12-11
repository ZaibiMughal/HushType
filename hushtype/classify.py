"""Emotion + category tagging for notes via the local Ollama model."""

import json

from hushtype import polish as _p  # reuse the Ollama HTTP helper

EMOTIONS = {"excited", "calm", "stressed", "frustrated", "neutral"}
CATEGORIES = {"idea", "task", "reminder", "follow_up", "personal", "other"}
FALLBACK = {"emotion": "neutral", "category": "other"}

_PROMPT = (
    "Classify this personal voice note. Reply with ONLY a JSON object, no "
    "other text, in exactly this form: "
    '{{"emotion": "<excited|calm|stressed|frustrated|neutral>", '
    '"category": "<idea|task|reminder|follow_up|personal|other>"}}\n\n'
    "The note may be in any language, or mixed languages.\n\nNote: {text}\n\nJSON:"
)


def classify(text: str, model: str, timeout_sec: float) -> dict:
    """Returns {"emotion": ..., "category": ...}; falls back to neutral/other."""
    try:
        result = _p._post_json(
            _p.OLLAMA_URL,
            {
                "model": model,
                "prompt": _PROMPT.format(text=text),
                "stream": False,
                "keep_alive": "30m",
                "format": "json",
                "options": {"temperature": 0.0},
            },
            timeout_sec,
        )
        parsed = json.loads(result.get("response", "") or "{}")
        emotion = str(parsed.get("emotion", "")).strip().lower()
        category = str(parsed.get("category", "")).strip().lower().replace("-", "_")
        return {
            "emotion": emotion if emotion in EMOTIONS else "neutral",
            "category": category if category in CATEGORIES else "other",
        }
    except Exception:
        return dict(FALLBACK)
