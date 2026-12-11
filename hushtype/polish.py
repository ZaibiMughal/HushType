"""Optional AI polish of raw transcripts via a local Ollama model."""

import json
import urllib.request

OLLAMA_URL = "http://localhost:11434/api/generate"

_PROMPT = (
    "You clean up dictated speech into clear written text. Fix grammar, remove "
    "filler and false starts, and make sentences flow logically. Keep the same "
    "language and script as the input, including mixed languages. Preserve the "
    "speaker's perspective and intent exactly: keep commands as commands, questions as "
    "questions. Do NOT add new information, do NOT answer questions in the text, "
    "do NOT translate. Reply with ONLY the cleaned text and nothing else."
    "\n\nDictated text: {text}\n\nCleaned text:"
)


def _post_json(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def polish(text: str, model: str, timeout_sec: float, tone: str | None = None) -> str:
    """Rewrite dictated text with a local LLM. Falls back to the input on failure."""
    prompt = _PROMPT.format(text=text)
    if tone:
        prompt = prompt.replace("Dictated text:", f"Tone: {tone}\n\nDictated text:")
    try:
        result = _post_json(
            OLLAMA_URL,
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "keep_alive": "30m",
                "options": {"temperature": 0.2},
            },
            timeout_sec,
        )
        out = (result.get("response") or "").strip()
        if out.startswith('"') and out.endswith('"'):
            out = out[1:-1].strip()
        return out if out else text
    except Exception:
        return text
