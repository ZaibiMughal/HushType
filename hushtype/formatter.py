"""Platform formatting: end a dictation with "format it for WhatsApp" (or
gmail/notion/linear/linkedin) and the text is rewritten for that platform and
copied to the clipboard — never pasted."""

import re

from hushtype import polish as _p


class FormatError(Exception):
    """Formatting unavailable (Ollama down / empty response)."""


_PROMPT = (
    "Rewrite this dictated text for the target platform described below. "
    "Keep the meaning and the speaker's intent exactly. HARD RULES: (1) never "
    "add specific times, dates, numbers, names, or commitments that were not "
    "spoken — if the speaker said 'tomorrow morning', write 'tomorrow "
    "morning', not a clock time. (2) No vague corporate filler; expand and "
    "elaborate detail exactly as far as the platform style below directs, "
    "and no further. (3) The text comes from speech "
    "recognition and may contain misheard words; silently correct a nonsense "
    "word to the real term it obviously sounds like in context (e.g. a "
    "garbled word before 'feature' in a software task is likely a technical "
    "term). (4) If the speaker frames it as 'create a ticket/post/email "
    "about X', produce the artifact about X directly — do not describe the "
    "act of creating it. Keep the same language and script as the input, "
    "including mixed languages. Reply with ONLY the rewritten text, no commentary.\n\n"
    "Target platform style: {profile}\n\nDictated text: {text}\n\nRewritten:"
)


# Early declarations of intent, checked in the first part of the dictation.
# "sticker" covers Whisper's common mishearing of "ticket".
_OPENERS = re.compile(
    r"(?:^|\.\s+|,\s*)(?:and\s+)?(?:"
    r"(?:this|the)\s+(?:ticket|sticker|issue)\s+is\s+(?:for|about)"
    r"|this\s+is\s+a\s+(?:ticket|issue)\s+(?:for|about)"
    r"|create\s+a\s+(?:linear\s+)?(?:ticket|issue)\s+for"
    r")",
    re.IGNORECASE,
)
_OPENER_WINDOW = 250  # only trust declarations made early in the dictation


def extract_format_target(text: str, profiles: dict) -> tuple[str, str | None]:
    """Detect formatting intent.

    Two forms: a trailing command ("... format it as a ticket in linear")
    which is stripped from the text, or an early declaration ("this ticket is
    for the billing team ...") which is kept — it carries real content.
    Returns (text_for_formatting, profile_key or None).
    """
    aliases = {}
    for key, prof in profiles.items():
        for alias in prof.get("aliases", [key]):
            aliases[alias.lower()] = key
    # longest aliases first so "linear ticket" wins over "ticket"
    alias_pattern = "|".join(
        re.escape(a) for a in sorted(aliases, key=len, reverse=True)
    )
    # Accepts natural phrasings: "format it for X", "form it as a ticket in
    # linear", "make it a ticket", "turn this into a linkedin post".
    # Bare "form" requires it/this so "fill this form in notion" never triggers.
    pattern = re.compile(
        r",?\s*(?:and\s+)?"
        r"(?:(?:form|format|make|turn)\s+(?:it|this)\s+|format\s+)"
        r"(?:into\s+|for\s+|as\s+|in\s+)?"
        r"(?:an?\s+)?(" + alias_pattern + r")"
        r"(?:\s+(?:in|on|for)\s+(?:an?\s+)?(" + alias_pattern + r"))?"
        r"[\s.!?]*$",
        re.IGNORECASE,
    )
    m = pattern.search(text)
    if m:
        remainder = text[: m.start()].rstrip(" ,")
        chosen = m.group(2) or m.group(1)  # "ticket in linear" -> "linear"
        return remainder, aliases[chosen.lower()]
    if "linear" in profiles and _OPENERS.search(text[:_OPENER_WINDOW]):
        return text, "linear"
    return text, None


def format_text(text: str, profile_prompt: str, model: str, timeout_sec: float) -> str:
    """Rewrite text for the platform. Raises FormatError when unavailable."""
    try:
        result = _p._post_json(
            _p.OLLAMA_URL,
            {
                "model": model,
                "prompt": _PROMPT.format(profile=profile_prompt, text=text),
                "stream": False,
                "keep_alive": "30m",
                "options": {"temperature": 0.1},
            },
            timeout_sec,
        )
    except Exception as e:
        raise FormatError(str(e)) from e
    out = (result.get("response") or "").strip()
    if out.startswith('"') and out.endswith('"'):
        out = out[1:-1].strip()
    if not out:
        raise FormatError("empty response")
    return out
