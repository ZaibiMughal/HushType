"""Writing style per kind of app: formal, casual or very casual.

Applied by rules to every dictation, so it works without Ollama:
- formal: capitals and full punctuation, as transcribed
- casual: capitals, but no period at the very end (how people text)
- very casual: also no capital at the start of sentences

When AI polish is on, the style also sets the tone of the rewrite.
"""

import re
from collections.abc import Callable

STYLES = ("formal", "casual", "very_casual")
CATEGORIES = ("personal", "work", "email", "code", "other")

_SENTENCE_START = re.compile(r"(^|[.!?]\s+|\n\s*)([A-Z][a-z']+)\b")


def category_for(app: str, window: str, app_categories: dict[str, list[str]]) -> str:
    """Category of the app being typed into. The window title is checked
    too, so Gmail or Slack in a browser count as email or work."""
    haystack = f"{app} {window}".lower()
    for category, needles in app_categories.items():
        if any(n.lower() in haystack for n in needles):
            return category
    return "other"


def apply(
    text: str, style: str, is_common: Callable[[str], bool] = lambda w: True
) -> str:
    """Reshape text for a style. is_common(word) says whether a capitalized
    sentence-start word is ordinary English (so "Priya" keeps its capital in
    very casual style while "Sure" becomes "sure")."""
    if style not in ("casual", "very_casual") or not text:
        return text
    out = text.rstrip()
    if out.endswith(".") and not out.endswith(".."):
        out = out[:-1]
    if style == "very_casual":

        def lower(m):
            word = m.group(2)
            if word == "I" or word.startswith("I'") or not is_common(word):
                return m.group(0)
            return m.group(1) + word.lower()

        out = _SENTENCE_START.sub(lower, out)
    return out


def polish_tone(category: str, style: str) -> str:
    """The tone AI polish should use."""
    if category == "code":
        return "technical"
    return "professional" if style == "formal" else "casual"
