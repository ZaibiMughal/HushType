"""Voice notes: dictations starting with a note phrase are kept in the local
history (category and emotion tagged) instead of being pasted."""

import re


def extract_note(text: str, phrases: list[str]) -> str | None:
    """If text STARTS with a note phrase, return the note body (capitalized).

    Returns None when the dictation is not a note. The phrase must be the
    beginning of the utterance; mentioning it mid-sentence never triggers.
    """
    stripped = text.strip()
    low = stripped.lower()
    for phrase in phrases:
        p = phrase.lower().strip()
        if low == p:
            return ""
        m = re.match(re.escape(p) + r"[\s,.:;–—-]+", low)
        if m:
            body = stripped[m.end() :].strip()
            return body[:1].upper() + body[1:] if body else ""
    return None
