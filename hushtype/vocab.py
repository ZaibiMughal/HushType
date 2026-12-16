"""Add a word to the dictionary by voice.

"Add Vercel to the dictionary, spelled V E R C E L" is an action, not text
to paste. So is a spelling followed by "add it": "Whenever I say Versal,
it is V E R C E L, not V E R S A L. Please add it to the dictionary."
Whisper writes spelled letters as "V-E-R-C-E-L", and often fuses "add"
with the next word ("Adversal to the dictionary"), so both are
handled. When the word was spelled and Whisper heard something else for it,
that misheard form is returned too, so it can become a correction.
"""

import re
from pathlib import Path

_COMMAND = re.compile(
    r"^\W*(?:please\W+)?add?(?P<fused>(?=\w))?(?P<before>.*?)"
    r"\b(?:to|in|into)\s+(?:the\s+|my\s+|a\s+|your\s+)?dictionary\b(?P<after>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_SPELL = re.compile(
    r"\b(?:it'?s\s+|it\s+is\s+|which\s+is\s+|that'?s\s+)?"
    r"(?:spelled|spelt|spelling|spells?)\b(?:\s+(?:as|like))?",
    re.IGNORECASE,
)
# single letters joined by hyphens, spaces, commas or dots: V-E-R-C-E-L
_LETTERS = re.compile(r"(?<!['’])\b[A-Za-z](?:[\s,.\-]+[A-Za-z]\b)+")
# "... Please add it to the dictionary." after the word was spelled
_ADD_IT = re.compile(
    r"^(?P<body>.+?)\W*(?:(?:please|can\s+you|could\s+you)\s+)?add\s+"
    r"(?:it|this|that|this\s+word|the\s+word)\s+(?:to|in|into)\s+"
    r"(?:the\s+|my\s+|a\s+|your\s+)?dictionary\W*$",
    re.IGNORECASE | re.DOTALL,
)
_NOT_BEFORE = re.compile(r"\bnot\W*$", re.IGNORECASE)
_HEARD = re.compile(r"\b(?:say|not)\s+([^\W\d_][\w'-]*)", re.IGNORECASE)
_FILLER = re.compile(r"^\W*(?:the\s+)?(?:words?|name|term)?\b\W*|\W+$", re.IGNORECASE)


def _spelled(text: str) -> str | None:
    m = _LETTERS.search(text)
    if not m:
        return None
    letters = re.sub(r"[^A-Za-z]", "", m.group(0))
    return letters if len(letters) >= 2 else None


def _add_spelled_word(text: str) -> tuple[str, str | None] | None:
    """A spelling, then "add it to the dictionary". The word must have been
    spelled letter by letter, and "not V E R S A L" is the wrong spelling."""
    m = _ADD_IT.match(text.strip())
    if not m or len(m.group("body").split()) > 40:
        return None
    body = m.group("body")
    spelling = None
    for run in _LETTERS.finditer(body):
        letters = re.sub(r"[^A-Za-z]", "", run.group(0))
        if len(letters) >= 3 and not _NOT_BEFORE.search(body[: run.start()]):
            spelling = letters
            break
    if spelling is None:
        return None
    # keep the casing if the word was also said as written ("Supabase")
    word = next(
        (
            w
            for w in re.findall(r"[\w'-]+", body)
            if w.lower() == spelling.lower() and not w.isupper()
        ),
        spelling[0].upper() + spelling[1:].lower(),
    )
    heard = next(
        (h for h in _HEARD.findall(body) if len(h) >= 3 and h.lower() != word.lower()),
        None,
    )
    return word, heard


def extract_add_word(text: str) -> tuple[str, str | None] | None:
    """(word to add, what Whisper heard for it if different) when the whole
    dictation is an "add ... to the dictionary" command, else None."""
    m = _COMMAND.match(text.strip())
    if not m:
        return _add_spelled_word(text)
    before, after = m.group("before"), m.group("after")
    if m.group("fused") is not None and len(before.split()) != 1:
        return None  # "Adversal to the dictionary" fuses one word, no more
    if before.strip() and re.search(r"\w", _SPELL.split(after)[0]):
        return None  # "add a section to the dictionary page": not a command
    spelling = None
    spoken_part = before if before.strip() else after
    for source in (after, before):
        spell = _SPELL.search(source)
        if not spell:
            continue
        tail = source[spell.end() :]
        spelling = _spelled(tail)
        if spelling is None:  # "spelled VERCEL" as one word
            one = re.match(r"\W*([A-Za-z][A-Za-z0-9]*)", tail)
            spelling = one.group(1) if one else None
        if not before.strip() or source is before:
            spoken_part = source[: spell.start()]
        break
    spoken = _FILLER.sub("", spoken_part.strip())
    spoken = " ".join(spoken.split())
    if spelling is None:
        letters = _spelled(spoken) if re.search(r"[A-Za-z]-[A-Za-z]", spoken) else None
        if letters:
            spelling, spoken = letters, ""
    if spelling:
        word = (
            spoken
            if re.sub(r"\W", "", spoken).lower() == spelling.lower()
            else spelling[0].upper() + spelling[1:].lower()
        )
        heard = spoken if spoken and spoken.lower() != word.lower() else None
        if heard and (len(heard.split()) > 2 or len(heard) < 3):
            heard = None  # too unlike a single misheard word to learn from
        return word, heard
    if not spoken or len(spoken.split()) > 3:
        return None
    return spoken, None


def add_word(path: Path, word: str) -> bool:
    """Append word to the dictionary file unless it is already there (any
    case). Returns True if it was added."""
    path = Path(path)
    lines = (
        [line.strip() for line in path.read_text().splitlines()]
        if path.exists()
        else []
    )
    lines = [line for line in lines if line]
    if word.lower() in (line.lower() for line in lines):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*lines, word]) + "\n")
    return True
