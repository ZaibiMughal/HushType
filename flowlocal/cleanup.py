import re

_FILLERS = re.compile(r"(,\s*)?\b(?:u+m+|u+h+|erm+|hmm+|you know|i mean)\b([,.])?\s*",
                      re.IGNORECASE)


def _drop_filler(m: re.Match) -> str:
    lead, trail = m.group(1), m.group(2)
    if trail == ".":
        return ". "
    if lead and trail == ",":
        return ", "  # filler between clauses: keep the clause comma
    return " "
_REPEATS = re.compile(r"\b([A-Za-z']+)(\s+\1\b)+", re.IGNORECASE)
_LEADING_SO_LIKE = re.compile(r"(?:(?<=^)|(?<=[.!?]\s))(?:so|like)\b,?\s+",
                              re.IGNORECASE)
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.!?;:])")
_MULTI_SPACE = re.compile(r"[ \t]{2,}")
_SENTENCE_STARTS = re.compile(r"(^|[.!?]\s+)([a-z])")


def apply_corrections(text: str, corrections: dict[str, str]) -> str:
    """Deterministic whole-word fixes for words Whisper habitually mishears
    (e.g. 'superbase' -> 'Supabase'). Case-insensitive, user-editable."""
    for wrong, right in corrections.items():
        text = re.sub(r"\b" + re.escape(wrong) + r"\b", right, text,
                      flags=re.IGNORECASE)
    return text


def clean(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    text = _FILLERS.sub(_drop_filler, text)
    text = _REPEATS.sub(r"\1", text)
    while True:  # cascade: "So, like, anyway..." sheds one leader per pass
        stripped = _LEADING_SO_LIKE.sub("", text)
        if stripped == text:
            break
        text = stripped
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    text = _MULTI_SPACE.sub(" ", text)
    text = re.sub(r",\s*,", ",", text)
    text = re.sub(r"^\s*[,.]\s*", "", text)
    text = _SENTENCE_STARTS.sub(lambda m: m.group(1) + m.group(2).upper(), text)
    return text.strip()
